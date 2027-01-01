import csv
import io
import json
import re
import unicodedata
from collections import defaultdict

from psycopg import errors

from unicode.db import DictConnection
from unicode.models.student import (
    ImportReport,
    ParseResult,
    RowIssue,
    Student,
    StudentRow,
    StudentStatus,
)

MAX_REGISTRATION_LEN = 20
MAX_EMAIL_LEN = 254
MAX_NAME_LEN = 120
MAX_CLASS_GROUP_LEN = 40

_REGISTRATION_RE = re.compile(r"^[0-9]+$")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")
_ACTIVE_STATUS_ALIASES = {"active", "ativa", "ativo"}
_LOCKED_STATUS_ALIASES = {
    "locked",
    "trancada",
    "trancado",
    "inactive",
    "inativa",
    "inativo",
    "blocked",
    "bloqueada",
    "bloqueado",
}


def normalize_student_status(
    raw: str | None,
    *,
    default: StudentStatus = "active",
) -> StudentStatus:
    """Normalize a PT-BR or EN enrollment status string into 'active' or 'locked'."""
    if raw is None:
        return default
    cleaned_raw = raw.strip()
    if not cleaned_raw:
        raise ValueError("situação inválida (esperado: 'ativa'/'active' ou 'trancada'/'locked')")
    nfkd = unicodedata.normalize("NFKD", cleaned_raw)
    cleaned = "".join(c for c in nfkd if not unicodedata.combining(c)).lower()
    if cleaned in _ACTIVE_STATUS_ALIASES:
        return "active"
    if cleaned in _LOCKED_STATUS_ALIASES:
        return "locked"
    raise ValueError("situação inválida (esperado: 'ativa'/'active' ou 'trancada'/'locked')")


def _validate_registration(
    raw: str,
    *,
    empty_message: str = "matrícula não pode ser vazia",
) -> str:
    reg = raw.strip()
    if not reg:
        raise ValueError(empty_message)
    if not _REGISTRATION_RE.fullmatch(reg):
        raise ValueError("matrícula deve conter apenas dígitos")
    if len(reg) > MAX_REGISTRATION_LEN:
        raise ValueError(f"matrícula deve ter no máximo {MAX_REGISTRATION_LEN} dígitos")
    return reg


def _validate_email(
    raw: str,
    *,
    empty_message: str = "email não pode ser vazio",
) -> str:
    em = raw.strip().lower()
    if not em:
        raise ValueError(empty_message)
    if _CONTROL_CHARS_RE.search(em) or not _EMAIL_RE.fullmatch(em):
        raise ValueError("email inválido")
    if len(em) > MAX_EMAIL_LEN:
        raise ValueError(f"email deve ter no máximo {MAX_EMAIL_LEN} caracteres")
    return em


def _validate_name(raw: str | None) -> str | None:
    if raw is None:
        return None
    cleaned = raw.strip()
    if not cleaned:
        return None
    if _CONTROL_CHARS_RE.search(cleaned):
        raise ValueError("nome contém caracteres inválidos")
    if len(cleaned) > MAX_NAME_LEN:
        raise ValueError(f"nome deve ter no máximo {MAX_NAME_LEN} caracteres")
    return cleaned


def _validate_class_group(raw: str | None) -> str | None:
    if raw is None:
        return None
    cleaned = raw.strip()
    if not cleaned:
        return None
    if "/" in cleaned or _CONTROL_CHARS_RE.search(cleaned):
        raise ValueError("turma não pode conter '/' nem caracteres de controle")
    if len(cleaned) > MAX_CLASS_GROUP_LEN:
        raise ValueError(f"turma deve ter no máximo {MAX_CLASS_GROUP_LEN} caracteres")
    return cleaned


class StudentConflictError(Exception):
    """Raised when creating or updating a student causes a conflict with an existing record."""


class StudentNotFoundError(Exception):
    """Raised when a student registration is not found."""


class CsvFormatError(Exception):
    """Raised when the CSV structure is fundamentally unparseable."""


def _normalize_header_name(name: str) -> str:
    cleaned = name.strip()
    nfkd = unicodedata.normalize("NFKD", cleaned)
    without_accents = "".join(c for c in nfkd if not unicodedata.combining(c))
    normalized = without_accents.lower().replace("-", "").replace("_", "").replace(" ", "")
    if "matricula" in normalized:
        return "matricula"
    if "email" in normalized or "mail" in normalized:
        return "email"
    if "nome" in normalized:
        return "nome"
    if "turma" in normalized:
        return "turma"
    if normalized in {"status", "situacao", "situacaocadastral"}:
        return "status"
    return normalized


def parse_students_csv(text: str) -> ParseResult:
    """Parse and validate student CSV text without accessing the database.

    Raises CsvFormatError if the file is empty or headers are invalid.
    """
    stripped = text.strip()
    if not stripped:
        raise CsvFormatError("arquivo vazio")

    # Remove BOM if present
    text = text.removeprefix("\ufeff")

    lines = text.splitlines()
    header_line = ""
    header_idx = -1
    for idx, line in enumerate(lines):
        if line.strip():
            header_line = line
            header_idx = idx
            break

    if header_idx == -1:
        raise CsvFormatError("arquivo vazio")

    # Detect delimiter
    delimiter = ";" if header_line.count(";") > header_line.count(",") else ","

    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    try:
        raw_rows = list(reader)
    except Exception as e:
        raise CsvFormatError(f"erro ao processar CSV: {e}") from e

    # Find the header row in parsed rows
    header_row = raw_rows[header_idx]
    normalized_headers: list[str] = [_normalize_header_name(h) for h in header_row]

    # Check header duplicates
    seen_headers: set[str] = set()
    for h in normalized_headers:
        if h in seen_headers:
            raise CsvFormatError(f"coluna repetida no cabeçalho: {h}")
        seen_headers.add(h)

    if "matricula" not in seen_headers or "email" not in seen_headers:
        raise CsvFormatError("coluna obrigatória ausente (esperadas: 'email' e 'matricula')")

    reg_col = normalized_headers.index("matricula")
    email_col = normalized_headers.index("email")
    name_col = normalized_headers.index("nome") if "nome" in seen_headers else None
    class_col = normalized_headers.index("turma") if "turma" in seen_headers else None
    status_col = normalized_headers.index("status") if "status" in seen_headers else None

    expected_cols = len(header_row)
    issues: list[RowIssue] = []

    # Temporary storage for validation and deduplication
    parsed_candidates: list[StudentRow] = []

    for line_num, row in enumerate(raw_rows[header_idx + 1 :], start=header_idx + 2):
        # Skip completely empty lines
        if not row or not any(field.strip() for field in row):
            continue

        if len(row) != expected_cols:
            issues.append(
                RowIssue(
                    line_number=line_num,
                    message=f"esperadas {expected_cols} colunas, encontradas {len(row)}",
                    kind="error",
                )
            )
            continue

        raw_reg = row[reg_col]
        raw_email = row[email_col]
        raw_name = row[name_col] if name_col is not None else None
        raw_class = row[class_col] if class_col is not None else None
        raw_status = row[status_col].strip() if status_col is not None else ""

        errors_list: list[str] = []
        norm_reg = ""
        norm_email = ""
        norm_name: str | None = None
        norm_class: str | None = None

        try:
            norm_reg = _validate_registration(raw_reg, empty_message="matrícula vazia")
        except ValueError as exc:
            errors_list.append(str(exc))

        try:
            norm_email = _validate_email(raw_email, empty_message="email vazio")
        except ValueError as exc:
            errors_list.append(str(exc))

        try:
            norm_name = _validate_name(raw_name)
        except ValueError as exc:
            errors_list.append(str(exc))

        try:
            norm_class = _validate_class_group(raw_class)
        except ValueError as exc:
            errors_list.append(str(exc))

        parsed_status: StudentStatus | None = None
        if raw_status:
            try:
                parsed_status = normalize_student_status(raw_status)
            except ValueError as exc:
                errors_list.append(str(exc))

        if errors_list:
            issues.append(
                RowIssue(
                    line_number=line_num,
                    message="; ".join(errors_list),
                    kind="error",
                )
            )
            continue

        parsed_candidates.append(
            StudentRow(
                line_number=line_num,
                registration=norm_reg,
                email=norm_email,
                name=norm_name,
                class_group=norm_class,
                status=parsed_status,
            )
        )

    # In-file duplicate checking
    # 1. Exact identical lines -> keep first, warn others
    unique_rows: list[StudentRow] = []
    seen_exact: dict[tuple[str, str, str | None, str | None, StudentStatus | None], int] = {}

    for cand in parsed_candidates:
        key = (cand.registration, cand.email, cand.name, cand.class_group, cand.status)
        if key in seen_exact:
            issues.append(
                RowIssue(
                    line_number=cand.line_number,
                    message=f"linha idêntica à linha {seen_exact[key]}; considerada uma vez",
                    kind="warning",
                )
            )
        else:
            seen_exact[key] = cand.line_number
            unique_rows.append(cand)

    # 2. Conflicting registrations or emails
    reg_to_lines = defaultdict(list)
    email_to_lines = defaultdict(list)
    for cand in unique_rows:
        reg_to_lines[cand.registration].append(cand.line_number)
        email_to_lines[cand.email].append(cand.line_number)

    conflicting_regs = {r: lines for r, lines in reg_to_lines.items() if len(lines) > 1}
    conflicting_emails = {e: lines for e, lines in email_to_lines.items() if len(lines) > 1}

    valid_rows: list[StudentRow] = []
    for cand in unique_rows:
        is_conflict = False
        if cand.registration in conflicting_regs:
            lines_str = ", ".join(map(str, conflicting_regs[cand.registration]))
            issues.append(
                RowIssue(
                    line_number=cand.line_number,
                    message=f"matrícula {cand.registration} repetida nas linhas {lines_str}",
                    kind="error",
                )
            )
            is_conflict = True
        elif cand.email in conflicting_emails:
            lines_str = ", ".join(map(str, conflicting_emails[cand.email]))
            issues.append(
                RowIssue(
                    line_number=cand.line_number,
                    message=f"email {cand.email} repetido nas linhas {lines_str}",
                    kind="error",
                )
            )
            is_conflict = True

        if not is_conflict:
            valid_rows.append(cand)

    issues.sort(key=lambda x: (x.line_number, 0 if x.kind == "warning" else 1))
    return ParseResult(valid_rows=valid_rows, issues=issues)


def import_students(
    conn: DictConnection,
    parsed: ParseResult,
    *,
    source: str,
    actor: str = "admin",
) -> ImportReport:
    """Import parsed student rows into the database using savepoints.

    Runs within the caller's transaction. Concurrency conflicts on email
    are captured as row errors without aborting other rows.
    """
    created = 0
    updated = 0
    unchanged = 0
    issues: list[RowIssue] = list(parsed.issues)

    for cand in parsed.valid_rows:
        try:
            with conn.transaction():
                existing = conn.execute(
                    "SELECT registration, email, name, class_group, status FROM students "
                    "WHERE registration = %s FOR UPDATE",
                    (cand.registration,),
                ).fetchone()

                if existing is None:
                    insert_status = cand.status if cand.status is not None else "active"
                    conn.execute(
                        "INSERT INTO students (registration, email, name, class_group, status) "
                        "VALUES (%s, %s, %s, %s, %s)",
                        (
                            cand.registration,
                            cand.email,
                            cand.name,
                            cand.class_group,
                            insert_status,
                        ),
                    )
                    created += 1
                else:
                    new_name = cand.name if cand.name is not None else existing["name"]
                    existing_class = existing["class_group"]
                    new_class = (
                        cand.class_group if cand.class_group is not None else existing_class
                    )
                    new_email = cand.email
                    existing_status = normalize_student_status(
                        str(existing.get("status") or "active")
                    )
                    new_status = cand.status if cand.status is not None else existing_status

                    if (
                        new_email == existing["email"]
                        and new_name == existing["name"]
                        and new_class == existing["class_group"]
                        and new_status == existing_status
                    ):
                        unchanged += 1
                    else:
                        conn.execute(
                            "UPDATE students SET email = %s, name = %s, class_group = %s, "
                            "status = %s WHERE registration = %s",
                            (new_email, new_name, new_class, new_status, cand.registration),
                        )
                        updated += 1
        except errors.UniqueViolation:
            issues.append(
                RowIssue(
                    line_number=cand.line_number,
                    message=f"email {cand.email} já pertence a outra matrícula",
                    kind="error",
                )
            )

    issues.sort(key=lambda x: (x.line_number, 0 if x.kind == "warning" else 1))

    # Audit log
    audit_details = {
        "source": source,
        "created": created,
        "updated": updated,
        "unchanged": unchanged,
        "rejected": len([i for i in issues if i.kind == "error"]),
    }
    conn.execute(
        "INSERT INTO audit_log (actor, action, details) VALUES (%s, %s, %s)",
        (actor, "import_csv", json.dumps(audit_details)),
    )

    return ImportReport(
        created=created,
        updated=updated,
        unchanged=unchanged,
        issues=issues,
    )


def list_students(
    conn: DictConnection,
    *,
    class_group: str | None = None,
    status: StudentStatus | None = None,
) -> list[Student]:
    """List students ordered by registration ASC, optionally filtered by class_group and status."""
    clauses: list[str] = []
    params: list[str] = []
    if class_group is not None:
        clauses.append("class_group = %s")
        params.append(class_group)
    if status is not None:
        clauses.append("status = %s")
        params.append(normalize_student_status(status))

    where_sql = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = conn.execute(
        "SELECT registration, email, name, class_group, created_at, status "
        f"FROM students{where_sql} ORDER BY registration ASC",
        tuple(params),
    ).fetchall()

    return [
        Student(
            registration=row["registration"],
            email=row["email"],
            name=row["name"],
            class_group=row["class_group"],
            created_at=row["created_at"],
            status=normalize_student_status(str(row.get("status") or "active")),
        )
        for row in rows
    ]


def create_student(
    conn: DictConnection,
    registration: str,
    email: str,
    name: str | None = None,
    class_group: str | None = None,
    *,
    status: str = "active",
    actor: str = "admin",
) -> Student:
    """Create a new student with transaction and audit logging.

    Raises:
        ValueError: If registration, email, name, class_group, or status fails validation.
        StudentConflictError: If registration or email already exists.
    """
    reg = _validate_registration(registration)
    em = _validate_email(email)
    clean_name = _validate_name(name)
    clean_class = _validate_class_group(class_group)
    norm_status = normalize_student_status(status)

    with conn.transaction():
        existing_reg = conn.execute(
            "SELECT registration FROM students WHERE registration = %s",
            (reg,),
        ).fetchone()
        if existing_reg is not None:
            raise StudentConflictError(f"matrícula '{reg}' já cadastrada")

        existing_email = conn.execute(
            "SELECT registration FROM students WHERE email = %s",
            (em,),
        ).fetchone()
        if existing_email is not None:
            raise StudentConflictError(f"email '{em}' já cadastrado")

        try:
            row = conn.execute(
                "INSERT INTO students (registration, email, name, class_group, status) "
                "VALUES (%s, %s, %s, %s, %s) "
                "RETURNING registration, email, name, class_group, status, created_at",
                (reg, em, clean_name, clean_class, norm_status),
            ).fetchone()
        except errors.UniqueViolation as exc:
            raise StudentConflictError(f"conflito ao cadastrar aluno: {exc}") from exc

        assert row is not None

        audit_details = {
            "registration": reg,
            "email": em,
            "name": clean_name,
            "class_group": clean_class,
            "status": norm_status,
        }
        conn.execute(
            "INSERT INTO audit_log (actor, action, details) VALUES (%s, %s, %s)",
            (actor, "create_student", json.dumps(audit_details)),
        )

        return Student(
            registration=row["registration"],
            email=row["email"],
            name=row["name"],
            class_group=row["class_group"],
            created_at=row["created_at"],
            status=normalize_student_status(str(row.get("status") or norm_status)),
        )


def update_student(
    conn: DictConnection,
    registration: str,
    email: str,
    name: str | None = None,
    class_group: str | None = None,
    *,
    status: str | None = None,
    actor: str = "admin",
) -> Student:
    """Update an existing student with conflict check and audit logging.

    Raises:
        ValueError: If registration, email, name, class_group, or status fails validation.
        StudentNotFoundError: If registration is not found.
        StudentConflictError: If email is already in use by another student.
    """
    reg = _validate_registration(registration)
    em = _validate_email(email)
    clean_name = _validate_name(name)
    clean_class = _validate_class_group(class_group)
    requested_status = normalize_student_status(status) if status is not None else None

    with conn.transaction():
        existing = conn.execute(
            "SELECT registration, email, name, class_group, status, created_at FROM students "
            "WHERE registration = %s FOR UPDATE",
            (reg,),
        ).fetchone()
        if existing is None:
            raise StudentNotFoundError(f"aluno '{reg}' não encontrado")

        conflict = conn.execute(
            "SELECT registration FROM students WHERE email = %s AND registration <> %s",
            (em, reg),
        ).fetchone()
        if conflict is not None:
            raise StudentConflictError(
                f"email '{em}' já pertence a outro aluno ({conflict['registration']})"
            )

        prev_status = normalize_student_status(str(existing.get("status") or "active"))
        new_status = requested_status if requested_status is not None else prev_status

        try:
            row = conn.execute(
                "UPDATE students SET email = %s, name = %s, class_group = %s, status = %s "
                "WHERE registration = %s "
                "RETURNING registration, email, name, class_group, status, created_at",
                (em, clean_name, clean_class, new_status, reg),
            ).fetchone()
        except errors.UniqueViolation as exc:
            raise StudentConflictError(f"conflito ao atualizar aluno: {exc}") from exc

        assert row is not None

        audit_details = {
            "registration": reg,
            "email": em,
            "name": clean_name,
            "class_group": clean_class,
            "status": new_status,
            "previous": {
                "email": existing["email"],
                "name": existing["name"],
                "class_group": existing["class_group"],
                "status": prev_status,
            },
        }
        conn.execute(
            "INSERT INTO audit_log (actor, action, details) VALUES (%s, %s, %s)",
            (actor, "update_student", json.dumps(audit_details)),
        )

        return Student(
            registration=row["registration"],
            email=row["email"],
            name=row["name"],
            class_group=row["class_group"],
            created_at=row["created_at"],
            status=normalize_student_status(str(row.get("status") or new_status)),
        )


def set_student_status(
    conn: DictConnection,
    registration: str,
    status: str,
    *,
    actor: str = "admin",
) -> Student:
    """Update only a student's enrollment status with audit logging."""
    reg = registration.strip()
    if not reg:
        raise ValueError("matrícula não pode ser vazia")
    norm_status = normalize_student_status(status)

    with conn.transaction():
        existing = conn.execute(
            "SELECT registration, email, name, class_group, status, created_at "
            "FROM students WHERE registration = %s FOR UPDATE",
            (reg,),
        ).fetchone()
        if existing is None:
            raise StudentNotFoundError(f"aluno '{reg}' não encontrado")

        prev_status = normalize_student_status(str(existing.get("status") or "active"))
        row = conn.execute(
            "UPDATE students SET status = %s WHERE registration = %s "
            "RETURNING registration, email, name, class_group, status, created_at",
            (norm_status, reg),
        ).fetchone()
        assert row is not None

        audit_details = {
            "registration": reg,
            "status": norm_status,
            "previous_status": prev_status,
        }
        conn.execute(
            "INSERT INTO audit_log (actor, action, details) VALUES (%s, %s, %s)",
            (actor, "set_student_status", json.dumps(audit_details)),
        )

        return Student(
            registration=row["registration"],
            email=row["email"],
            name=row["name"],
            class_group=row["class_group"],
            created_at=row["created_at"],
            status=normalize_student_status(str(row.get("status") or norm_status)),
        )


def delete_student(
    conn: DictConnection,
    registration: str,
    *,
    actor: str = "admin",
) -> bool:
    """Delete a student and cascade to attempts, assignments, and sessions.

    Raises:
        StudentNotFoundError: If registration is not found.
    """
    reg = registration.strip()
    if not reg:
        raise StudentNotFoundError("matrícula não pode ser vazia")

    with conn.transaction():
        existing = conn.execute(
            "SELECT registration, email, name, class_group FROM students "
            "WHERE registration = %s FOR UPDATE",
            (reg,),
        ).fetchone()
        if existing is None:
            raise StudentNotFoundError(f"aluno '{reg}' não encontrado")

        conn.execute(
            "DELETE FROM attempts WHERE assignment_id IN ("
            "SELECT id FROM assignments WHERE student_registration = %s"
            ")",
            (reg,),
        )
        conn.execute(
            "DELETE FROM assignments WHERE student_registration = %s",
            (reg,),
        )
        conn.execute(
            "DELETE FROM sessions WHERE student_registration = %s",
            (reg,),
        )
        conn.execute(
            "DELETE FROM students WHERE registration = %s",
            (reg,),
        )

        audit_details = {
            "registration": reg,
            "email": existing["email"],
            "name": existing["name"],
            "class_group": existing["class_group"],
        }
        conn.execute(
            "INSERT INTO audit_log (actor, action, details) VALUES (%s, %s, %s)",
            (actor, "delete_student", json.dumps(audit_details)),
        )

        return True


def delete_class_group(
    conn: DictConnection,
    class_group: str,
    *,
    actor: str = "admin",
) -> int:
    """Delete all students in a class group with cascading delete and audit logging.

    Returns the count of deleted students (0 if none found).
    """
    target_class = class_group.strip()
    with conn.transaction():
        rows = conn.execute(
            "SELECT registration FROM students WHERE class_group = %s FOR UPDATE",
            (target_class,),
        ).fetchall()
        if not rows:
            return 0

        regs = [r["registration"] for r in rows]

        conn.execute(
            "DELETE FROM attempts WHERE assignment_id IN ("
            "SELECT id FROM assignments WHERE student_registration = ANY(%s)"
            ")",
            (regs,),
        )
        conn.execute(
            "DELETE FROM assignments WHERE student_registration = ANY(%s)",
            (regs,),
        )
        conn.execute(
            "DELETE FROM sessions WHERE student_registration = ANY(%s)",
            (regs,),
        )
        conn.execute(
            "DELETE FROM students WHERE registration = ANY(%s)",
            (regs,),
        )

        audit_details = {
            "class_group": target_class,
            "count": len(regs),
            "registrations": regs,
        }
        conn.execute(
            "INSERT INTO audit_log (actor, action, details) VALUES (%s, %s, %s)",
            (actor, "delete_class_group", json.dumps(audit_details)),
        )

        return len(regs)


def import_students_from_csv_bytes(
    conn: DictConnection,
    content: bytes,
    filename: str,
    *,
    actor: str = "admin",
) -> ImportReport:
    """Decode CSV bytes as utf-8-sig, parse and import students into database."""
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise CsvFormatError(f"falha ao decodificar arquivo CSV: {exc}") from exc

    parsed = parse_students_csv(text)
    return import_students(conn, parsed, source=filename, actor=actor)
