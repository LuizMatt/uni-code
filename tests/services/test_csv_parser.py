import pytest

from unicode.services.students import CsvFormatError, parse_students_csv


def test_parse_valid_comma_csv() -> None:
    csv_content = """email,matricula,nome,turma
alice@uni.edu,00123,Alice Smith,T01
bob@uni.edu,00124,Bob Jones,T01
"""
    result = parse_students_csv(csv_content)
    assert not result.has_errors
    assert len(result.valid_rows) == 2
    assert result.valid_rows[0].registration == "00123"
    assert result.valid_rows[0].email == "alice@uni.edu"
    assert result.valid_rows[0].name == "Alice Smith"
    assert result.valid_rows[0].class_group == "T01"
    assert result.valid_rows[0].line_number == 2


def test_parse_semicolon_and_bom_and_accents() -> None:
    csv_content = "\ufeffE-mail;Matrícula;Nome Completo;Turma\nalice@uni.edu;00999;Alice;T02\n"
    result = parse_students_csv(csv_content)
    assert not result.has_errors
    assert len(result.valid_rows) == 1
    assert result.valid_rows[0].registration == "00999"
    assert result.valid_rows[0].email == "alice@uni.edu"


def test_empty_content_raises_format_error() -> None:
    with pytest.raises(CsvFormatError, match="arquivo vazio"):
        parse_students_csv("")
    with pytest.raises(CsvFormatError, match="arquivo vazio"):
        parse_students_csv("   \n\n  ")


def test_missing_required_columns_raises_format_error() -> None:
    with pytest.raises(CsvFormatError, match="coluna obrigatória ausente"):
        parse_students_csv("matricula,nome\n001,Alice")
    with pytest.raises(CsvFormatError, match="coluna obrigatória ausente"):
        parse_students_csv("email,nome\na@b.com,Alice")


def test_duplicate_header_column_raises_format_error() -> None:
    with pytest.raises(CsvFormatError, match="coluna repetida no cabeçalho"):
        parse_students_csv("email,matricula,email\na@b.com,001,c@d.com")


def test_invalid_field_formats() -> None:
    csv_content = """email,matricula,nome,turma
invalid_email,00123,Alice,T01
alice@uni.edu,12a34,Alice,T01
bob@uni.edu,,Bob,T01
,00125,Charlie,T01
"""
    result = parse_students_csv(csv_content)
    assert result.has_errors
    assert len(result.valid_rows) == 0
    assert len(result.errors) == 4
    assert result.errors[0].line_number == 2
    assert "email inválido" in result.errors[0].message
    assert result.errors[1].line_number == 3
    assert "apenas dígitos" in result.errors[1].message
    assert result.errors[2].line_number == 4
    assert "matrícula vazia" in result.errors[2].message
    assert result.errors[3].line_number == 5
    assert "email vazio" in result.errors[3].message


def test_in_file_identical_duplicates_warn_and_deduplicate() -> None:
    csv_content = """email,matricula,nome,turma
alice@uni.edu,00123,Alice,T01
alice@uni.edu,00123,Alice,T01
"""
    result = parse_students_csv(csv_content)
    assert len(result.valid_rows) == 1
    assert len(result.warnings) == 1
    assert result.warnings[0].line_number == 3
    assert "linha idêntica à linha 2" in result.warnings[0].message


def test_in_file_conflicting_duplicates_reject_all() -> None:
    csv_content = """email,matricula,nome,turma
alice1@uni.edu,00123,Alice,T01
alice2@uni.edu,00123,Different Name,T01
bob@uni.edu,00124,Bob,T01
"""
    result = parse_students_csv(csv_content)
    assert len(result.valid_rows) == 1
    assert result.valid_rows[0].registration == "00124"
    assert any("matrícula 00123 repetida nas linhas 2, 3" in e.message for e in result.errors)


def test_in_file_duplicate_email_different_registration_reject_all() -> None:
    csv_content = """email,matricula,nome,turma
same@uni.edu,00123,Alice,T01
same@uni.edu,00124,Bob,T01
"""
    result = parse_students_csv(csv_content)
    assert len(result.valid_rows) == 0
    assert any("email same@uni.edu repetido nas linhas 2, 3" in e.message for e in result.errors)


def test_extra_columns_ignored_and_empty_fields_become_none() -> None:
    csv_content = """email,matricula,nome,turma,notes
alice@uni.edu,00123,,,some extra note
"""
    result = parse_students_csv(csv_content)
    assert not result.has_errors
    assert len(result.valid_rows) == 1
    assert result.valid_rows[0].name is None
    assert result.valid_rows[0].class_group is None


def test_parse_csv_with_optional_status_column_and_aliases() -> None:
    csv_content = """email,matricula,nome,turma,situacao
a@uni.edu,00101,Alice,T01,ativa
b@uni.edu,00102,Bob,T01,trancada
c@uni.edu,00103,Carol,T01,LOCKED
d@uni.edu,00104,Dan,T01,
e@uni.edu,00105,Eve,T01,desconhecido
"""
    result = parse_students_csv(csv_content)
    assert len(result.valid_rows) == 4
    assert [r.status for r in result.valid_rows] == ["active", "locked", "locked", None]
    assert len(result.errors) == 1
    assert result.errors[0].line_number == 6
    assert "situação inválida" in result.errors[0].message


def test_parse_csv_enforces_max_lengths_and_disallowed_chars() -> None:
    long_reg = "1" * 21
    long_name = "N" * 121
    long_email = f"{'a' * 247}@uni.edu"
    long_class = "C" * 41
    csv_content = (
        "email,matricula,nome,turma\n"
        f"a@uni.edu,{long_reg},Alice,T01\n"
        f"b@uni.edu,00102,{long_name},T01\n"
        f"{long_email},00103,Carol,T01\n"
        f"d@uni.edu,00104,Dan,{long_class}\n"
        "e@uni.edu,00105,Eve,2026/1\n"
        "f@uni.edu,2026/01,Frank,T01\n"
    )
    result = parse_students_csv(csv_content)
    assert len(result.valid_rows) == 0
    assert len(result.errors) == 6
    assert "no máximo 20 dígitos" in result.errors[0].message
    assert "no máximo 120 caracteres" in result.errors[1].message
    assert "no máximo 254 caracteres" in result.errors[2].message
    assert "no máximo 40 caracteres" in result.errors[3].message
    assert "turma não pode conter '/'" in result.errors[4].message
    assert "apenas dígitos" in result.errors[5].message
