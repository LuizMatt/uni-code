import React, { useEffect, useState } from "react";
import { StudentGradesSummary, StudentStatus } from "../../api/types";
import { createStudent, updateStudent } from "../../api/client";
import { useToast } from "../../context/ToastContext";
import { Button } from "../atoms/Button";
import { Modal } from "../molecules/Modal";

const MAX_REGISTRATION_LEN = 20;
const MAX_NAME_LEN = 120;
const MAX_EMAIL_LEN = 254;
const MAX_CLASS_GROUP_LEN = 40;

const REGISTRATION_RE = /^[0-9]+$/;
const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
// eslint-disable-next-line no-control-regex
const CONTROL_CHARS_RE = /[\x00-\x1f\x7f]/;

type FieldKey = "registration" | "name" | "email" | "classGroup";
type FieldErrors = Partial<Record<FieldKey, string>>;

interface StudentModalProps {
  isOpen: boolean;
  mode: "create" | "edit";
  student?: StudentGradesSummary | null;
  onClose: () => void;
  onSuccess: () => void;
}

export const StudentModal: React.FC<StudentModalProps> = ({
  isOpen,
  mode,
  student,
  onClose,
  onSuccess,
}) => {
  const [registration, setRegistration] = useState("");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [classGroup, setClassGroup] = useState("");
  const [status, setStatus] = useState<StudentStatus>("active");
  const [errors, setErrors] = useState<FieldErrors>({});
  const [loading, setLoading] = useState(false);
  const toast = useToast();

  useEffect(() => {
    if (isOpen) {
      setErrors({});
      if (mode === "edit" && student) {
        setRegistration(student.registration);
        setName(student.name ?? "");
        setEmail(student.email);
        setClassGroup(student.class_group ?? "");
        setStatus(student.status);
      } else {
        setRegistration("");
        setName("");
        setEmail("");
        setClassGroup("");
        setStatus("active");
      }
    }
  }, [isOpen, mode, student]);

  if (!isOpen) return null;

  const clearFieldError = (field: FieldKey) => {
    setErrors((prev) => {
      if (!prev[field]) return prev;
      const next = { ...prev };
      delete next[field];
      return next;
    });
  };

  const validateForm = (): FieldErrors => {
    const nextErrors: FieldErrors = {};

    if (mode === "create") {
      const cleanReg = registration.trim();
      if (!cleanReg) {
        nextErrors.registration = "A matrícula é obrigatória.";
      } else if (!REGISTRATION_RE.test(cleanReg)) {
        nextErrors.registration = "A matrícula deve conter apenas dígitos numéricos.";
      } else if (cleanReg.length > MAX_REGISTRATION_LEN) {
        nextErrors.registration = `A matrícula deve ter no máximo ${MAX_REGISTRATION_LEN} dígitos.`;
      }
    }

    const cleanName = name.trim();
    if (cleanName) {
      if (CONTROL_CHARS_RE.test(cleanName)) {
        nextErrors.name = "O nome contém caracteres inválidos.";
      } else if (cleanName.length > MAX_NAME_LEN) {
        nextErrors.name = `O nome deve ter no máximo ${MAX_NAME_LEN} caracteres.`;
      }
    }

    const cleanEmail = email.trim().toLowerCase();
    if (!cleanEmail) {
      nextErrors.email = "O email é obrigatório.";
    } else if (CONTROL_CHARS_RE.test(cleanEmail) || !EMAIL_RE.test(cleanEmail)) {
      nextErrors.email = "Informe um endereço de email válido.";
    } else if (cleanEmail.length > MAX_EMAIL_LEN) {
      nextErrors.email = `O email deve ter no máximo ${MAX_EMAIL_LEN} caracteres.`;
    }

    const cleanClass = classGroup.trim();
    if (cleanClass) {
      if (cleanClass.includes("/") || CONTROL_CHARS_RE.test(cleanClass)) {
        nextErrors.classGroup = "A turma não pode conter '/' nem caracteres de controle.";
      } else if (cleanClass.length > MAX_CLASS_GROUP_LEN) {
        nextErrors.classGroup = `A turma deve ter no máximo ${MAX_CLASS_GROUP_LEN} caracteres.`;
      }
    }

    return nextErrors;
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();

    const validationErrors = validateForm();
    if (Object.keys(validationErrors).length > 0) {
      setErrors(validationErrors);
      return;
    }

    if (mode !== "create" && !student) return;
    setLoading(true);

    try {
      if (mode === "create") {
        await createStudent({
          registration: registration.trim(),
          email: email.trim(),
          name: name.trim() || null,
          class_group: classGroup.trim() || null,
          status,
        });
        toast.success("Aluno criado com sucesso!");
      } else if (student) {
        await updateStudent(student.registration, {
          email: email.trim(),
          name: name.trim() || null,
          class_group: classGroup.trim() || null,
          status,
        });
        toast.success("Dados do aluno atualizados com sucesso!");
      }
      onSuccess();
      onClose();
    } catch (err: unknown) {
      if (err instanceof Error) {
        toast.error(err.message);
      } else {
        toast.error("Erro ao salvar aluno.");
      }
    } finally {
      setLoading(false);
    }
  };

  const inputClass = (hasError: boolean) =>
    `bg-slate-950 border ${
      hasError ? "border-rose-500 focus:border-rose-400" : "border-slate-700 focus:border-emerald-500"
    } rounded-lg px-3 py-2 text-sm text-white focus:outline-none w-full`;

  return (
    <Modal isOpen={isOpen} onClose={onClose} disabled={loading} maxWidthClass="max-w-md">
      <div className="flex items-center justify-between p-4 border-b border-slate-700">
        <h3 className="text-lg font-semibold text-white">
          {mode === "create" ? "Novo Aluno" : "Editar Aluno"}
        </h3>
        <Button variant="ghost" size="xs" icon="mdi-close" onClick={onClose} disabled={loading}>
          Fechar
        </Button>
      </div>

      <form noValidate onSubmit={handleSubmit} className="p-5 space-y-4">
        <div>
          <label
            htmlFor="student-registration"
            className="text-xs font-semibold text-slate-300 uppercase tracking-wider block mb-1"
          >
            Matrícula <span className="text-rose-400">*</span>
          </label>
          <input
            id="student-registration"
            type="text"
            inputMode="numeric"
            maxLength={MAX_REGISTRATION_LEN}
            disabled={mode === "edit" || loading}
            value={registration}
            onChange={(e) => {
              setRegistration(e.target.value);
              clearFieldError("registration");
            }}
            aria-invalid={Boolean(errors.registration)}
            aria-describedby={errors.registration ? "student-registration-error" : undefined}
            placeholder="ex: 202401001"
            className={`${inputClass(Boolean(errors.registration))} disabled:opacity-50 disabled:bg-slate-900 disabled:cursor-not-allowed font-mono`}
          />
          {errors.registration && (
            <p id="student-registration-error" role="alert" className="text-xs text-rose-400 mt-1">
              {errors.registration}
            </p>
          )}
          {mode === "edit" && (
            <p className="text-[11px] text-slate-400 mt-1">
              A matrícula é a chave de identificação do aluno e não pode ser alterada.
            </p>
          )}
        </div>

        <div>
          <label
            htmlFor="student-name"
            className="text-xs font-semibold text-slate-300 uppercase tracking-wider block mb-1"
          >
            Nome Completo
          </label>
          <input
            id="student-name"
            type="text"
            maxLength={MAX_NAME_LEN}
            disabled={loading}
            value={name}
            onChange={(e) => {
              setName(e.target.value);
              clearFieldError("name");
            }}
            aria-invalid={Boolean(errors.name)}
            aria-describedby={errors.name ? "student-name-error" : undefined}
            placeholder="ex: Maria da Silva"
            className={inputClass(Boolean(errors.name))}
          />
          {errors.name && (
            <p id="student-name-error" role="alert" className="text-xs text-rose-400 mt-1">
              {errors.name}
            </p>
          )}
        </div>

        <div>
          <label
            htmlFor="student-email"
            className="text-xs font-semibold text-slate-300 uppercase tracking-wider block mb-1"
          >
            Email <span className="text-rose-400">*</span>
          </label>
          <input
            id="student-email"
            type="email"
            maxLength={MAX_EMAIL_LEN}
            disabled={loading}
            value={email}
            onChange={(e) => {
              setEmail(e.target.value);
              clearFieldError("email");
            }}
            aria-invalid={Boolean(errors.email)}
            aria-describedby={errors.email ? "student-email-error" : undefined}
            placeholder="ex: maria@faculdade.edu.br"
            className={`${inputClass(Boolean(errors.email))} font-mono text-xs sm:text-sm`}
          />
          {errors.email && (
            <p id="student-email-error" role="alert" className="text-xs text-rose-400 mt-1">
              {errors.email}
            </p>
          )}
        </div>

        <div>
          <label
            htmlFor="student-class-group"
            className="text-xs font-semibold text-slate-300 uppercase tracking-wider block mb-1"
          >
            Turma
          </label>
          <input
            id="student-class-group"
            type="text"
            maxLength={MAX_CLASS_GROUP_LEN}
            disabled={loading}
            value={classGroup}
            onChange={(e) => {
              setClassGroup(e.target.value);
              clearFieldError("classGroup");
            }}
            aria-invalid={Boolean(errors.classGroup)}
            aria-describedby={errors.classGroup ? "student-class-group-error" : undefined}
            placeholder="ex: T01"
            className={`${inputClass(Boolean(errors.classGroup))} font-mono`}
          />
          {errors.classGroup && (
            <p id="student-class-group-error" role="alert" className="text-xs text-rose-400 mt-1">
              {errors.classGroup}
            </p>
          )}
        </div>

        <div>
          <label
            htmlFor="student-status"
            className="text-xs font-semibold text-slate-300 uppercase tracking-wider block mb-1"
          >
            Situação da Matrícula
          </label>
          <select
            id="student-status"
            disabled={loading}
            value={status}
            onChange={(e) => setStatus(e.target.value as StudentStatus)}
            className="bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-emerald-500 w-full"
          >
            <option value="active">Ativa (acesso SSH liberado)</option>
            <option value="locked">Trancada (acesso SSH bloqueado)</option>
          </select>
        </div>

        <div className="flex items-center justify-end space-x-3 pt-3 border-t border-slate-700/60">
          <Button variant="secondary" size="md" onClick={onClose} disabled={loading}>
            Cancelar
          </Button>
          <Button
            type="submit"
            variant="primary"
            size="md"
            icon="mdi-check"
            loading={loading}
            loadingText="Salvando..."
          >
            {mode === "create" ? "Criar Aluno" : "Salvar Aluno"}
          </Button>
        </div>
      </form>
    </Modal>
  );
};
