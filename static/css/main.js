document.addEventListener("DOMContentLoaded", () => {
  const cursoSelect = document.getElementById("cursoSelect");
  const professorSelect = document.getElementById("professorSelect");
  const opcoesUc = document.querySelectorAll(".uc-opcao");

  if (!cursoSelect || !professorSelect || opcoesUc.length === 0) {
    console.error("Confira os IDs cursoSelect/professorSelect e as opções .uc-opcao.");
    return;
  }

  function atualizarOpcoes() {
    const cursoId = cursoSelect.value;

    // Mostra apenas professores do curso escolhido. O seletor continua habilitado.
    for (const professor of professorSelect.options) {
      if (!professor.value) continue;

      professor.hidden =
        cursoId !== "" && professor.dataset.cursoId !== cursoId;
    }

    // Se o curso mudar, limpa a seleção anterior de professor.
    const professorAtual = professorSelect.selectedOptions[0];
    if (
      professorAtual &&
      professorAtual.value &&
      professorAtual.dataset.cursoId !== cursoId
    ) {
      professorSelect.value = "";
    }

    // As caixas das UCs aparecem assim que o curso é escolhido.
    for (const opcao of opcoesUc) {
      opcao.hidden =
        cursoId === "" || opcao.dataset.cursoId !== cursoId;
    }
  }

  cursoSelect.addEventListener("change", atualizarOpcoes);
  atualizarOpcoes();
}); 
document.addEventListener("DOMContentLoaded", () => {
  const cursoSelect = document.getElementById("cursoSelect");
  const professorSelect = document.getElementById("professorSelect");
  const opcoesUc = document.querySelectorAll(".uc-opcao");

  if (!cursoSelect || opcoesUc.length === 0) return;

  function atualizarTela() {
    const cursoId = cursoSelect.value;

    opcoesUc.forEach((opcao) => {
      const pertenceAoCurso = opcao.dataset.cursoId === cursoId;

      // Usamos display diretamente para evitar conflito com o CSS.
      opcao.style.display = pertenceAoCurso ? "block" : "none";

      // Ao trocar de curso, desmarca UCs que não pertencem ao curso selecionado.
      if (!pertenceAoCurso) {
        const checkbox = opcao.querySelector('input[type="checkbox"]');
        if (checkbox) checkbox.checked = false;
      }
    });

    // Filtra também os professores pelo curso, se o seletor existir.
    if (professorSelect) {
      Array.from(professorSelect.options).forEach((opcao) => {
        if (!opcao.value) {
          opcao.hidden = false;
          return;
        }

        opcao.hidden =
          cursoId !== "" && opcao.dataset.cursoId !== cursoId;
      });
    }
  }

  cursoSelect.addEventListener("change", atualizarTela);
  atualizarTela();
});