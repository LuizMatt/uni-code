"""Seed script to populate initial test students, assignments, and submissions in UniCode."""

import argparse

import psycopg

from unicode.config import get_settings
from unicode.db import close_pool, get_pool
from unicode.models.student import StudentStatus
from unicode.services.assignments import draw_assignments
from unicode.services.questions import scan_and_validate_questions_dir, sync_questions

STUDENTS: list[tuple[str, str, str, str, StudentStatus]] = [
    ("202601001", "lucas.silva@aluno.dev", "Lucas Silva", "TURMA-A", "active"),
    ("202601002", "beatriz.mendes@aluno.dev", "Beatriz Mendes", "TURMA-A", "active"),
    ("202601003", "rodrigo.souza@aluno.dev", "Rodrigo Souza", "TURMA-A", "active"),
    ("202601004", "camila.rocha@aluno.dev", "Camila Rocha", "TURMA-B", "active"),
    ("202601099", "marcos.lima@aluno.dev", "Marcos Lima", "TURMA-B", "locked"),
]


def reset_database() -> None:
    """Truncate all application tables using the owner role to restore a clean state."""
    settings = get_settings()
    with psycopg.connect(settings.migrations_database_url) as conn:
        conn.execute(
            "TRUNCATE TABLE audit_log, sessions, attempts, assignments, questions, units, students "
            "RESTART IDENTITY CASCADE"
        )
        conn.commit()


def run_seed(*, reset: bool = False) -> None:
    if reset:
        print("[0/4] Restaurando banco de dados para estado limpo...")
        reset_database()

    settings = get_settings()
    pool = get_pool()

    with pool.connection() as conn:
        print("[1/4] Sincronizando catálogo de questões...")
        catalog = scan_and_validate_questions_dir(settings.questions_dir)
        sync_questions(conn, catalog)

        print("[2/4] Cadastrando alunos de teste...")
        for reg, email, name, turma, st_status in STUDENTS:
            conn.execute(
                """
                INSERT INTO students (registration, email, name, class_group, status)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (registration) DO UPDATE
                SET email = EXCLUDED.email,
                    name = EXCLUDED.name,
                    class_group = EXCLUDED.class_group,
                    status = EXCLUDED.status
                """,
                (reg, email, name, turma, st_status),
            )

        print("[3/4] Sorteando questões (assignments) para alunos de teste...")
        # Alunos 1, 2 e 3 iniciam a unit-01
        a1_draw = draw_assignments(conn, "202601001", "unit-01", actor="seed")
        a2_draw = draw_assignments(conn, "202601002", "unit-01", actor="seed")
        a3_draw = draw_assignments(conn, "202601003", "unit-01", actor="seed")

        print("[4/4] Simulando submissões e tentativas...")
        # Aluno 1: 1ª questão aprovada (0.5 ponto, state='passed')
        if a1_draw.assignments:
            first_asg = a1_draw.assignments[0]
            conn.execute(
                """
                INSERT INTO attempts (
                    assignment_id, number, status, tests_total, tests_passed,
                    output, code, finished_at
                )
                VALUES (%s, 1, 'passed', 3, 3, 'All tests passed.', '# seed passed', now())
                ON CONFLICT (assignment_id, number) DO NOTHING
                """,
                (first_asg.id,),
            )
            conn.execute(
                """
                UPDATE assignments
                SET state = 'passed', points = 0.5
                WHERE id = %s
                """,
                (first_asg.id,),
            )

        # Aluna 2: 2 tentativas reprovadas na 1ª questão (pending, 1 tentativa restante)
        if a2_draw.assignments:
            asg2 = a2_draw.assignments[0]
            conn.execute(
                """
                INSERT INTO attempts (
                    assignment_id, number, status, tests_total, tests_passed,
                    output, code, finished_at
                )
                VALUES (%s, 1, 'failed', 2, 1, 'AssertionError: 2 != 3', '# seed fail 1', now()),
                       (%s, 2, 'failed', 2, 0, 'AssertionError: None != 5', '# seed fail 2', now())
                ON CONFLICT (assignment_id, number) DO NOTHING
                """,
                (asg2.id, asg2.id),
            )

        # Aluno 3: 3 tentativas esgotadas na 1ª questão (state='exhausted', 0 pontos)
        if a3_draw.assignments:
            asg3 = a3_draw.assignments[0]
            conn.execute(
                """
                INSERT INTO attempts (
                    assignment_id, number, status, tests_total, tests_passed,
                    output, code, finished_at
                )
                VALUES (%s, 1, 'failed', 2, 0, 'Test fail', '# seed fail 1', now()),
                       (%s, 2, 'failed', 2, 0, 'Test fail', '# seed fail 2', now()),
                       (%s, 3, 'failed', 2, 0, 'Test fail', '# seed fail 3', now())
                ON CONFLICT (assignment_id, number) DO NOTHING
                """,
                (asg3.id, asg3.id, asg3.id),
            )
            conn.execute(
                """
                UPDATE assignments
                SET state = 'exhausted', points = 0.0
                WHERE id = %s
                """,
                (asg3.id,),
            )

        conn.commit()
        print("✔ Seed concluído com sucesso!")


def main() -> None:
    parser = argparse.ArgumentParser(description="Popula dados iniciais de teste no UniCode.")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Limpa todas as tabelas antes de popular os dados iniciais.",
    )
    args = parser.parse_args()
    try:
        run_seed(reset=args.reset)
    finally:
        close_pool()


if __name__ == "__main__":
    main()

