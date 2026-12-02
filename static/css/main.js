document.addEventListener("DOMContentLoaded", () => {
  const form = document.getElementById("formAssociarUcs");
  const cursoSelect = document.getElementById("cursoSelect");
  const professorSelect = document.getElementById("professorSelect");

  if (!form || !cursoSelect || !professorSelect) {
    console.error("Não encontrei o formulário, o curso ou o professor.");
    return;
  }

  function filtrarProfessores() {
    const cursoId = cursoSelect.value;

    Array.from(professorSelect.options).forEach((opcao) => {
      if (!opcao.value) {
        opcao.hidden = false;
        return;
      }

      opcao.hidden =
        cursoId !== "" && opcao.dataset.cursoId !== cursoId;
    });

    const selecionado = professorSelect.selectedOptions[0];

    if (
      selecionado &&
      selecionado.value &&
      selecionado.dataset.cursoId !== cursoId
    ) {
      professorSelect.value = "";
    }
  }

  cursoSelect.addEventListener("change", filtrarProfessores);
  filtrarProfessores();

  form.addEventListener("submit", (event) => {
    const professor = professorSelect.selectedOptions[0];

    if (!professor || !professor.value) {
      event.preventDefault();
      alert("Selecione um professor.");
      return;
    }

    const ucsMarcadas = Array.from(
      form.querySelectorAll('input[name="uc_ids"]:checked')
    );

    if (ucsMarcadas.length === 0) {
      event.preventDefault();
      alert("Marque pelo menos uma UC.");
      return;
    }

    const cursoProfessor = professor.dataset.cursoId;

    const ucDeOutroCurso = ucsMarcadas.some((checkbox) => {
      const cursoUc =
        checkbox.dataset.cursoId ||
        checkbox.closest("[data-curso-id]")?.dataset.cursoId;

      return cursoUc !== cursoProfessor;
    });

    if (ucDeOutroCurso) {
      event.preventDefault();
      alert("Você marcou uma UC que não pertence ao curso deste professor.");
    }
  });
});