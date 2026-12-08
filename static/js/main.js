document.addEventListener("DOMContentLoaded", () => {
  const cursoSelect = document.getElementById("cursoSelect");
  const professorSelect = document.getElementById("professorSelect");
  const opcoesUc = document.querySelectorAll(".uc-opcao");
  const avisoSemUcs = document.getElementById("semUcs");
  const form = document.getElementById("formAssociarUcs");

  // FILTRA PROFESSORES E UCS CONFORME O CURSO ESCOLHIDO
  if (cursoSelect && professorSelect) {
    function atualizar() {
      const cursoId = cursoSelect.value;

      Array.from(professorSelect.options).forEach((opcao) => {
        if (!opcao.value) return;

        const cursosDoProfessor = (opcao.dataset.cursoIds || "")
          .split(",")
          .map((id) => id.trim());

        const mostrar =
          cursoId !== "" && cursosDoProfessor.includes(cursoId);

        opcao.hidden = !mostrar;
        opcao.disabled = !mostrar;
      });

      professorSelect.value = "";

      let quantasUcs = 0;

      opcoesUc.forEach((opcao) => {
        const pertenceAoCurso =
          cursoId !== "" && opcao.dataset.cursoId === cursoId;

        opcao.style.setProperty(
          "display",
          pertenceAoCurso ? "block" : "none",
          "important"
        );

        if (pertenceAoCurso) {
          quantasUcs++;
        } else {
          const checkbox = opcao.querySelector('input[type="checkbox"]');
          if (checkbox) checkbox.checked = false;
        }
      });

      if (avisoSemUcs) {
        avisoSemUcs.style.display =
          cursoId !== "" && quantasUcs === 0 ? "block" : "none";
      }
    }

    cursoSelect.addEventListener("change", atualizar);
    atualizar();
  }

  // VALIDAÇÃO DO FORMULÁRIO DE ASSOCIAR UCS
  if (form) {
    form.addEventListener("submit", (event) => {
      if (!cursoSelect.value || !professorSelect.value) {
        event.preventDefault();
        alert("Selecione o curso e o professor.");
        return;
      }

      const marcouUc =
        form.querySelectorAll('input[name="uc_ids"]:checked').length > 0;

      if (!marcouUc) {
        event.preventDefault();
        alert("Marque pelo menos uma UC do curso.");
      }
    });
  }
});

// EDIÇÃO DE PROFESSORES
function editarProfessor(id, nome, categoria, cursoIds) {
  const formulario = document.getElementById("formProfessor");

  formulario.action = formulario.dataset.editarUrl.replace("999999", id);

  document.getElementById("profNome").value = nome;
  document.getElementById("profCategoria").value = categoria || "";

  // marca os cursos do professor
  const ids = String(cursoIds || "")
    .split(",")
    .map((x) => x.trim())
    .filter((x) => x !== "");

  formulario
    .querySelectorAll('input[name="curso_ids"]')
    .forEach((cb) => {
      cb.checked = ids.includes(cb.value);
    });

  document.getElementById("tituloFormulario").textContent =
    "Editar professor";

  document.getElementById("botaoProfessor").textContent =
    "Salvar alterações";

  document.getElementById("botaoCancelar").style.display =
    "inline-block";

  formulario.scrollIntoView({ behavior: "smooth" });
}

// CANCELAR EDIÇÃO
function cancelarEdicao() {
  const formulario = document.getElementById("formProfessor");

  formulario.action = formulario.dataset.novoUrl || formulario.action;

  formulario.reset();

  document.getElementById("tituloFormulario").textContent =
    "Novo professor";

  document.getElementById("botaoProfessor").textContent =
    "Salvar professor";

  document.getElementById("botaoCancelar").style.display =
    "none";
}