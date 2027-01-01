import React, { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { apiFetch, deleteClassGroup, deleteStudent } from "../api/client";
import { StudentGradesSummary, StudentStatus, StudentsResponse } from "../api/types";
import { useToast } from "../context/ToastContext";
import { Button } from "../components/atoms/Button";
import { StatusBadge } from "../components/atoms/StatusBadge";
import { StudentModal } from "../components/organisms/StudentModal";
import { ImportCsvModal } from "../components/organisms/ImportCsvModal";
import { ConfirmDeleteModal } from "../components/organisms/ConfirmDeleteModal";

type DeleteTarget =
  | { type: "student"; student: StudentGradesSummary }
  | { type: "class"; classGroup: string }
  | null;

export const StudentsPage: React.FC = () => {
  const [students, setStudents] = useState<StudentGradesSummary[]>([]);
  const [search, setSearch] = useState("");
  const [selectedGroup, setSelectedGroup] = useState<string>("ALL");
  const [selectedStatus, setSelectedStatus] = useState<"ALL" | StudentStatus>("ALL");
  const [loading, setLoading] = useState(true);
  const toast = useToast();

  // Modals state
  const [isCreateOpen, setIsCreateOpen] = useState(false);
  const [editingStudent, setEditingStudent] = useState<StudentGradesSummary | null>(null);
  const [isImportOpen, setIsImportOpen] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<DeleteTarget>(null);
  const [deleteLoading, setDeleteLoading] = useState(false);

  const loadStudents = useCallback(async () => {
    try {
      const res = await apiFetch<StudentsResponse>("/api/students");
      setStudents(res.students);
    } catch (err: unknown) {
      if (err instanceof Error) {
        toast.error(err.message);
      } else {
        toast.error("Erro ao carregar alunos.");
      }
    }
  }, [toast]);

  useEffect(() => {
    loadStudents().finally(() => setLoading(false));
  }, [loadStudents]);

  const handleOpenDelete = (target: DeleteTarget) => {
    setDeleteTarget(target);
  };

  const handleConfirmDelete = async () => {
    if (!deleteTarget) return;

    setDeleteLoading(true);

    try {
      if (deleteTarget.type === "student") {
        await deleteStudent(deleteTarget.student.registration);
        toast.success(`Aluno ${deleteTarget.student.registration} excluído com sucesso!`);
      } else {
        await deleteClassGroup(deleteTarget.classGroup);
        toast.success(`Turma ${deleteTarget.classGroup} apagada com sucesso!`);
        setSelectedGroup("ALL");
      }
      setDeleteTarget(null);
      await loadStudents();
    } catch (err: unknown) {
      if (err instanceof Error) {
        toast.error(err.message);
      } else {
        toast.error("Erro ao realizar a exclusão.");
      }
    } finally {
      setDeleteLoading(false);
    }
  };

  if (loading) {
    return <div className="text-center py-12 text-slate-400 text-sm">Carregando alunos...</div>;
  }

  // Extract unique classes
  const classes = Array.from(
    new Set(students.map((s) => s.class_group).filter((c): c is string => !!c))
  ).sort();

  // Extract all unit codes
  const unitCodes = Array.from(
    new Set(students.flatMap((s) => Object.keys(s.grades_by_unit)))
  ).sort();

  const filtered = students.filter((s) => {
    const matchesSearch =
      s.registration.includes(search) ||
      s.email.toLowerCase().includes(search.toLowerCase()) ||
      (s.name && s.name.toLowerCase().includes(search.toLowerCase()));

    const matchesGroup = selectedGroup === "ALL" || s.class_group === selectedGroup;
    const matchesStatus = selectedStatus === "ALL" || s.status === selectedStatus;
    return matchesSearch && matchesGroup && matchesStatus;
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white tracking-tight">Alunos e Notas</h1>
          <p className="text-xs text-slate-400 mt-1">Notas por unidade e pontuação total acumulada.</p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <input
            type="text"
            placeholder="Buscar aluno, email ou matrícula..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="bg-slate-950 border border-slate-700 rounded-lg px-3 py-1.5 text-xs text-white focus:outline-none focus:border-emerald-500 w-56"
          />

          <select
            value={selectedGroup}
            onChange={(e) => setSelectedGroup(e.target.value)}
            className="bg-slate-950 border border-slate-700 rounded-lg px-3 py-1.5 text-xs text-white focus:outline-none focus:border-emerald-500"
          >
            <option value="ALL">Todas as Turmas</option>
            {classes.map((c) => (
              <option key={c} value={c}>
                Turma {c}
              </option>
            ))}
          </select>

          <select
            aria-label="Filtrar por situação"
            value={selectedStatus}
            onChange={(e) => setSelectedStatus(e.target.value as "ALL" | StudentStatus)}
            className="bg-slate-950 border border-slate-700 rounded-lg px-3 py-1.5 text-xs text-white focus:outline-none focus:border-emerald-500"
          >
            <option value="ALL">Todas as Situações</option>
            <option value="active">Matrículas Ativas</option>
            <option value="locked">Matrículas Trancadas</option>
          </select>

          {selectedGroup !== "ALL" && (
            <Button
              variant="danger"
              size="sm"
              icon="mdi-delete-sweep-outline"
              onClick={() => handleOpenDelete({ type: "class", classGroup: selectedGroup })}
            >
              Apagar Turma {selectedGroup}
            </Button>
          )}

          <Button
            variant="secondary"
            size="sm"
            icon="mdi-file-upload-outline"
            onClick={() => setIsImportOpen(true)}
          >
            Importar CSV
          </Button>

          <Button
            variant="primary"
            size="sm"
            icon="mdi-account-plus-outline"
            onClick={() => setIsCreateOpen(true)}
          >
            Novo Aluno
          </Button>
        </div>
      </div>

      <div className="bg-slate-800/40 border border-slate-700/60 rounded-xl overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-800/80 text-xs uppercase text-slate-400 font-medium">
            <tr>
              <th className="px-4 py-3 whitespace-nowrap">Matrícula</th>
              <th className="px-4 py-3">Nome / Email</th>
              <th className="px-4 py-3 text-center whitespace-nowrap">Turma</th>
              <th className="px-4 py-3 text-center whitespace-nowrap">Situação</th>
              {unitCodes.map((u) => (
                <th key={u} className="px-4 py-3 text-center whitespace-nowrap">
                  {u}
                </th>
              ))}
              <th className="px-4 py-3 text-center font-bold text-white whitespace-nowrap">Total</th>
              <th className="px-4 py-3 text-right whitespace-nowrap">Ações</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-700/40 text-slate-200">
            {filtered.length === 0 ? (
              <tr>
                <td colSpan={6 + unitCodes.length} className="px-4 py-8 text-center text-slate-500 text-xs">
                  Nenhum aluno encontrado para os filtros selecionados.
                </td>
              </tr>
            ) : (
              filtered.map((s) => (
                <tr key={s.registration} className="hover:bg-slate-800/30 transition">
                  <td className="px-4 py-3 font-mono font-medium text-emerald-400 whitespace-nowrap">
                    <Link
                      to={`/alunos/${encodeURIComponent(s.registration)}`}
                      className="hover:underline"
                    >
                      {s.registration}
                    </Link>
                  </td>
                  <td className="px-4 py-3">
                    <div
                      className="font-medium text-white truncate max-w-[14rem] sm:max-w-xs lg:max-w-md"
                      title={s.name || undefined}
                    >
                      {s.name || "-"}
                    </div>
                    <div
                      className="text-xs text-slate-400 font-mono truncate max-w-[14rem] sm:max-w-xs lg:max-w-md"
                      title={s.email}
                    >
                      {s.email}
                    </div>
                  </td>
                  <td className="px-4 py-3 text-center text-xs whitespace-nowrap">
                    <span
                      className="bg-slate-800 px-2 py-0.5 rounded text-slate-300 font-mono inline-block max-w-[10rem] truncate align-bottom"
                      title={s.class_group || undefined}
                    >
                      {s.class_group || "-"}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-center whitespace-nowrap">
                    <StatusBadge status={s.status} />
                  </td>
                  {unitCodes.map((u) => (
                    <td key={u} className="px-4 py-3 text-center font-mono text-xs whitespace-nowrap">
                      {s.grades_by_unit[u] !== undefined ? s.grades_by_unit[u].toFixed(1) : "-"}
                    </td>
                  ))}
                  <td className="px-4 py-3 text-center font-mono font-bold text-emerald-400 whitespace-nowrap">
                    {s.total_points.toFixed(1)}
                  </td>
                  <td className="px-4 py-3 text-right whitespace-nowrap">
                    <div className="flex items-center justify-end space-x-1.5">
                      <Button
                        variant="secondary"
                        size="xs"
                        icon="mdi-pencil-outline"
                        onClick={() => setEditingStudent(s)}
                      >
                        Editar
                      </Button>
                      <Button
                        variant="danger-soft"
                        size="xs"
                        icon="mdi-delete-outline"
                        onClick={() => handleOpenDelete({ type: "student", student: s })}
                      >
                        Excluir
                      </Button>
                      <Button
                        to={`/alunos/${encodeURIComponent(s.registration)}`}
                        variant="secondary"
                        size="xs"
                        icon="mdi-history"
                      >
                        Histórico
                      </Button>
                    </div>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {/* Modal: Novo Aluno */}
      <StudentModal
        isOpen={isCreateOpen}
        mode="create"
        onClose={() => setIsCreateOpen(false)}
        onSuccess={loadStudents}
      />

      {/* Modal: Editar Aluno */}
      <StudentModal
        isOpen={editingStudent !== null}
        mode="edit"
        student={editingStudent}
        onClose={() => setEditingStudent(null)}
        onSuccess={loadStudents}
      />

      {/* Modal: Importar CSV */}
      <ImportCsvModal
        isOpen={isImportOpen}
        onClose={() => setIsImportOpen(false)}
        onSuccess={loadStudents}
      />

      {/* Modal: Confirmar Exclusão */}
      <ConfirmDeleteModal
        isOpen={deleteTarget !== null}
        title={
          deleteTarget?.type === "student"
            ? `Excluir Aluno ${deleteTarget.student.registration}`
            : deleteTarget?.type === "class"
            ? `Apagar Turma ${deleteTarget.classGroup}`
            : "Confirmar Exclusão"
        }
        message={
          deleteTarget?.type === "student"
            ? `Tem certeza que deseja excluir o aluno "${deleteTarget.student.name || deleteTarget.student.registration}" (${deleteTarget.student.email})?`
            : deleteTarget?.type === "class"
            ? `Tem certeza que deseja apagar a turma "${deleteTarget.classGroup}" e todos os alunos cadastrados nela?`
            : ""
        }
        confirmText={
          deleteTarget?.type === "student"
            ? "Excluir Aluno"
            : deleteTarget?.type === "class"
            ? "Apagar Turma"
            : "Excluir"
        }
        loading={deleteLoading}
        onClose={() => setDeleteTarget(null)}
        onConfirm={handleConfirmDelete}
      />
    </div>
  );
};
