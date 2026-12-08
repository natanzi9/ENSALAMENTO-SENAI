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
document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll(".btn-editar").forEach((botao) => {
    botao.addEventListener("click", () => {
      const formulario = document.getElementById("formUC");

      formulario.action = formulario.dataset.editarUrl.replace(
        /0$/,
        botao.dataset.id
      );

      document.getElementById("uc_nome").value = botao.dataset.nome;
      document.getElementById("uc_carga").value = botao.dataset.carga;
      document.getElementById("uc_curso").value = botao.dataset.cursoId;
      document.getElementById("botaoUC").textContent = "Salvar alterações";

      formulario.scrollIntoView({ behavior: "smooth" });
    });
  });
});
document.addEventListener("DOMContentLoaded", () => {
  const formulario = document.getElementById("formCurso");
  if (!formulario) return;

  document.querySelectorAll(".btn-editar-curso").forEach((botao) => {
    botao.addEventListener("click", () => {
      formulario.action = formulario.dataset.editarUrl.replace(
        "999999",
        botao.dataset.id
      );

      document.getElementById("curso_nome").value = botao.dataset.nome;
      document.getElementById("curso_carga").value = botao.dataset.carga;
      document.getElementById("curso_turno").value = botao.dataset.turno;
      document.getElementById("curso_local").value = botao.dataset.local;
      document.getElementById("botaoCurso").textContent = "Salvar alterações";

      formulario.scrollIntoView({ behavior: "smooth" });
    });
  });
});
document.addEventListener("DOMContentLoaded", () => {
  const form = document.getElementById("formAula");
  if (!form) return;

  document.querySelectorAll(".btn-editar-aula").forEach((botao) => {
    botao.addEventListener("click", () => {
      form.action = form.dataset.editarUrl.replace(
        "999999",
        botao.dataset.id
      );

      document.getElementById("aulaProfessor").value = botao.dataset.professor;
      document.getElementById("aulaUc").value = botao.dataset.uc;
      document.getElementById("aulaSala").value = botao.dataset.sala;
      document.getElementById("aulaInicio").value = botao.dataset.inicio;
      document.getElementById("aulaFim").value = botao.dataset.fim;

      const dias = botao.dataset.dias.split(",").map((dia) => dia.trim());
      document.querySelectorAll(".aula-dia").forEach((checkbox) => {
        checkbox.checked = dias.includes(checkbox.value);
      });

      document.getElementById("botaoAula").textContent = "Salvar alterações";
      document.getElementById("cancelarEdicaoAula").hidden = false;
      form.scrollIntoView({ behavior: "smooth" });
    });
  });
});

function cancelarEdicaoAula() {
  const form = document.getElementById("formAula");
  form.action = form.dataset.novaUrl;
  form.reset();

  document.getElementById("botaoAula").textContent = "Salvar aula";
  document.getElementById("cancelarEdicaoAula").hidden = true;
}