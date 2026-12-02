document.addEventListener("DOMContentLoaded", () => {
  const cursoSelect = document.getElementById("cursoSelect");
  const professorSelect = document.getElementById("professorSelect");
  const opcoesUc = document.querySelectorAll(".uc-opcao");
  const form = document.getElementById("formAssociarUcs");

  if (!cursoSelect || !professorSelect) {
    console.error("Não encontrei os seletores de curso e professor.");
    return;
  }

  function atualizar() {
    const cursoId = cursoSelect.value;

    // Mostra professores vinculados ao curso escolhido.
    Array.from(professorSelect.options).forEach((opcao) => {
      if (!opcao.value) return;

      const cursosDoProfessor = (opcao.dataset.cursoIds || "")
        .split(",")
        .map((id) => id.trim());

      opcao.hidden = !cursoId || !cursosDoProfessor.includes(cursoId);
    });

    professorSelect.value = "";

    // Mostra somente as UCs do curso escolhido.
    opcoesUc.forEach((opcao) => {
      const pertenceAoCurso =
        cursoId !== "" && opcao.dataset.cursoId === cursoId;

      opcao.style.setProperty(
        "display",
        pertenceAoCurso ? "block" : "none",
        "important"
      );

      if (!pertenceAoCurso) {
        const checkbox = opcao.querySelector('input[type="checkbox"]');
        if (checkbox) checkbox.checked = false;
      }
    });
  }

  cursoSelect.addEventListener("change", atualizar);
  atualizar();

  if (form) {
    form.addEventListener("submit", (event) => {
      if (!cursoSelect.value || !professorSelect.value) {
        event.preventDefault();
        alert("Selecione o curso e o professor.");
        return;
      }

      const marcouUc = Array.from(
        form.querySelectorAll('input[name="uc_ids"]:checked')
      ).length > 0;

      if (!marcouUc) {
        event.preventDefault();
        alert("Marque pelo menos uma UC do curso.");
      }
    });
  }
});