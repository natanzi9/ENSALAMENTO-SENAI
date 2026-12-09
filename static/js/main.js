document.addEventListener("DOMContentLoaded", () => {
  // Confirma exclusões antes de enviar os formulários.
  document.querySelectorAll("form[data-confirm]").forEach((formulario) => {
    formulario.addEventListener("submit", (evento) => {
      const mensagem = formulario.dataset.confirm || "Confirma esta exclusão?";
      if (!window.confirm(mensagem)) evento.preventDefault();
    });
  });

  // Editar curso usando o mesmo formulário do cadastro.
  const formularioCurso = document.getElementById("formCurso");
  if (formularioCurso) {
    const campo = (nome) => formularioCurso.querySelector(`[name="${nome}"]`);
    const botaoSalvar = document.getElementById("botaoCurso");
    const botaoCancelar = document.getElementById("cancelarEdicaoCurso");

    document.querySelectorAll(".btn-editar-curso").forEach((botao) => {
      botao.addEventListener("click", () => {
        formularioCurso.action = formularioCurso.dataset.editarUrl.replace(
          "999999",
          botao.dataset.id
        );
        campo("nome").value = botao.dataset.nome;
        campo("carga").value = botao.dataset.carga;
        campo("turno").value = botao.dataset.turno;
        campo("local_curso").value = botao.dataset.local;
        botaoSalvar.textContent = "Salvar alterações";
        botaoCancelar.hidden = false;
        formularioCurso.scrollIntoView({ behavior: "smooth", block: "center" });
      });
    });

    botaoCancelar.addEventListener("click", () => {
      formularioCurso.reset();
      formularioCurso.action = formularioCurso.dataset.novaUrl;
      botaoSalvar.textContent = "Salvar curso";
      botaoCancelar.hidden = true;
    });
  }

  // Editar UC usando o mesmo formulário do cadastro.
  const formularioUc = document.getElementById("formNovaUc");
  if (formularioUc) {
    const campo = (nome) => formularioUc.querySelector(`[name="${nome}"]`);
    const botaoSalvar = document.getElementById("botaoUc");
    const botaoCancelar = document.getElementById("cancelarEdicaoUc");

    document.querySelectorAll(".btn-editar-uc").forEach((botao) => {
      botao.addEventListener("click", () => {
        formularioUc.action = formularioUc.dataset.editarUrl.replace(
          "999999",
          botao.dataset.id
        );
        formularioUc.dataset.ucEditId = botao.dataset.id;
        campo("nome").value = botao.dataset.nome;
        campo("carga").value = botao.dataset.carga;
        campo("curso_id").value = botao.dataset.cursoId;
        botaoSalvar.textContent = "Salvar alterações";
        botaoCancelar.hidden = false;
        atualizarAvisoCargaUc();
        formularioUc.scrollIntoView({ behavior: "smooth", block: "center" });
      });
    });

    botaoCancelar.addEventListener("click", () => {
      formularioUc.reset();
      formularioUc.action = formularioUc.dataset.novaUrl;
      delete formularioUc.dataset.ucEditId;
      botaoSalvar.textContent = "Salvar UC";
      botaoCancelar.hidden = true;
      atualizarAvisoCargaUc();
    });
  }

  // Editar aula na própria página Salas e horários.
  const formularioAula = document.getElementById("formAula");
  if (formularioAula) {
    const titulo = document.getElementById("tituloFormularioAula");
    const salvar = document.getElementById("botaoSalvarAula");
    const cancelar = document.getElementById("cancelarEdicaoAula");
    const campo = (nome) => formularioAula.querySelector(`[name="${nome}"]`);

    function carregarEdicao(botao) {
      formularioAula.action = formularioAula.dataset.editarUrl.replace(
        "999999",
        botao.dataset.aulaId
      );
      campo("professor_id").value = botao.dataset.professorId;
      campo("uc_id").value = botao.dataset.ucId;
      campo("sala_id").value = botao.dataset.salaId;
      campo("inicio").value = botao.dataset.inicio;
      campo("fim").value = botao.dataset.fim;

      const diasMarcados = botao.dataset.dias
        .split(",")
        .map((dia) => dia.trim());
      formularioAula.querySelectorAll('[name="dias"]').forEach((checkbox) => {
        checkbox.checked = diasMarcados.includes(checkbox.value);
      });

      titulo.textContent = "Editar aula";
      salvar.textContent = "Salvar alterações";
      cancelar.hidden = false;
      formularioAula.scrollIntoView({ behavior: "smooth", block: "center" });
    }

    document.querySelectorAll(".btn-editar-aula").forEach((botao) => {
      botao.addEventListener("click", () => carregarEdicao(botao));
    });

    if (cancelar) {
      cancelar.addEventListener("click", () => {
        formularioAula.reset();
        formularioAula.action = formularioAula.dataset.novaUrl;
        titulo.textContent = "Nova aula";
        salvar.textContent = "Salvar aula";
        cancelar.hidden = true;
      });
    }

    const idEdicao = new URLSearchParams(window.location.search).get("editar_id");
    if (idEdicao) {
      const botao = document.querySelector(
        `.btn-editar-aula[data-aula-id="${idEdicao}"]`
      );
      if (botao) carregarEdicao(botao);
    }
  }

  // Calcula e avisa se a soma das cargas das UCs exceder a carga do curso.
  const seletorCursoUc = document.getElementById("cursoUcSelect");
  const cargaUcInput = document.getElementById("cargaNovaUc");
  const avisoCargaUc = document.getElementById("avisoCargaUc");
  const avisosCargasExistentes = document.getElementById("avisosCargasExistentes");

  function verificarCargasExistentes() {
    if (!seletorCursoUc || !avisosCargasExistentes) return;

    const sobrecargas = [];
    Array.from(seletorCursoUc.options).forEach((opcaoCurso) => {
      if (!opcaoCurso.value) return;

      const cursoId = opcaoCurso.value;
      const cargaCurso = Number(opcaoCurso.dataset.cargaCurso || 0);
      const cargaTotal = Array.from(
        document.querySelectorAll(".uc-carga-existente")
      )
        .filter((uc) => uc.dataset.cursoId === cursoId)
        .reduce((total, uc) => total + Number(uc.dataset.carga || 0), 0);

      if (cargaCurso && cargaTotal > cargaCurso) {
        sobrecargas.push(
          `${opcaoCurso.textContent.trim()}: UCs somam ${cargaTotal} h; carga do curso ${cargaCurso} h.`
        );
      }
    });

    avisosCargasExistentes.replaceChildren();
    avisosCargasExistentes.hidden = sobrecargas.length === 0;
    if (sobrecargas.length === 0) return;

    const titulo = document.createElement("strong");
    titulo.textContent = "Atenção: há cursos com a carga das UCs acima do limite.";
    avisosCargasExistentes.appendChild(titulo);

    const lista = document.createElement("ul");
    sobrecargas.forEach((texto) => {
      const item = document.createElement("li");
      item.textContent = texto;
      lista.appendChild(item);
    });
    avisosCargasExistentes.appendChild(lista);

    window.alert(
      `Atenção: a carga das UCs excede a carga de curso(s):\n\n${sobrecargas.join("\n")}`
    );
  }

  function atualizarAvisoCargaUc() {
    if (!formularioUc || !seletorCursoUc || !cargaUcInput || !avisoCargaUc) return;

    const cursoId = seletorCursoUc.value;
    const opcaoCurso = seletorCursoUc.selectedOptions[0];
    const cargaCurso = Number(opcaoCurso?.dataset.cargaCurso || 0);
    const cargaNova = Number(cargaUcInput.value || 0);
    const ucEmEdicao = formularioUc.dataset.ucEditId || "";

    if (!cursoId || !cargaCurso || !cargaNova) {
      avisoCargaUc.hidden = true;
      avisoCargaUc.textContent = "";
      avisoCargaUc.classList.remove("aviso-carga-erro", "aviso-carga-ok");
      return;
    }

    const cargaExistente = Array.from(
      document.querySelectorAll(".uc-carga-existente")
    )
      .filter((uc) =>
        uc.dataset.cursoId === cursoId && uc.dataset.ucId !== ucEmEdicao
      )
      .reduce((total, uc) => total + Number(uc.dataset.carga || 0), 0);

    const cargaTotal = cargaExistente + cargaNova;
    avisoCargaUc.hidden = false;
    avisoCargaUc.classList.remove("aviso-carga-erro", "aviso-carga-ok");

    if (cargaTotal > cargaCurso) {
      avisoCargaUc.textContent = `A soma das UCs ficará em ${cargaTotal} horas e ultrapassará a carga do curso (${cargaCurso} horas).`;
      avisoCargaUc.classList.add("aviso-carga-erro");
    } else if (cargaTotal === cargaCurso) {
      avisoCargaUc.textContent = `Carga horária completa: as UCs somam ${cargaTotal} horas, igual à carga do curso.`;
      avisoCargaUc.classList.add("aviso-carga-ok");
    } else {
      avisoCargaUc.hidden = true;
      avisoCargaUc.textContent = "";
    }
  }

  if (formularioUc) {
    seletorCursoUc?.addEventListener("change", atualizarAvisoCargaUc);
    cargaUcInput?.addEventListener("input", atualizarAvisoCargaUc);

    formularioUc.addEventListener("submit", (evento) => {
      atualizarAvisoCargaUc();
      if (!seletorCursoUc || !cargaUcInput) return;

      const opcaoCurso = seletorCursoUc.selectedOptions[0];
      const cursoId = seletorCursoUc.value;
      const cargaCurso = Number(opcaoCurso?.dataset.cargaCurso || 0);
      const cargaNova = Number(cargaUcInput.value || 0);
      const ucEmEdicao = formularioUc.dataset.ucEditId || "";

      const cargaExistente = Array.from(
        document.querySelectorAll(".uc-carga-existente")
      )
        .filter((uc) =>
          uc.dataset.cursoId === cursoId && uc.dataset.ucId !== ucEmEdicao
        )
        .reduce((total, uc) => total + Number(uc.dataset.carga || 0), 0);

      const cargaTotal = cargaExistente + cargaNova;
      if (cursoId && cargaCurso && cargaTotal > cargaCurso) {
        evento.preventDefault();
        const mensagem = `Não foi possível salvar. A soma das UCs ficaria em ${cargaTotal} horas, acima da carga do curso (${cargaCurso} horas).`;
        avisoCargaUc.hidden = false;
        avisoCargaUc.textContent = mensagem;
        avisoCargaUc.classList.add("aviso-carga-erro");
        window.alert(mensagem);
      }
    });

    atualizarAvisoCargaUc();
    verificarCargasExistentes();
  }

  // Mostrar somente professores e UCs do curso selecionado.
  const cursoSelect = document.getElementById("cursoSelect");
  const professorSelect = document.getElementById("professorSelect");
  const opcoesUc = document.querySelectorAll(".uc-opcao");
  const avisoUcs = document.getElementById("avisoUcs");

  if (cursoSelect && professorSelect && avisoUcs) {
    function atualizarVinculos() {
      const cursoId = cursoSelect.value;
      let visiveis = 0;

      opcoesUc.forEach((opcao) => {
        const pertenceAoCurso = cursoId !== "" && opcao.dataset.cursoId === cursoId;
        opcao.hidden = !pertenceAoCurso;
        if (pertenceAoCurso) {
          visiveis += 1;
        } else {
          const checkbox = opcao.querySelector('input[type="checkbox"]');
          if (checkbox) checkbox.checked = false;
        }
      });

      avisoUcs.textContent = cursoId
        ? "Esse curso ainda não tem UCs cadastradas."
        : "Selecione um curso para ver as UCs.";
      avisoUcs.hidden = visiveis > 0;

      Array.from(professorSelect.options).forEach((opcao) => {
        if (opcao.value) {
          opcao.hidden = cursoId !== "" && opcao.dataset.cursoId !== cursoId;
        }
      });

      const selecionado = professorSelect.selectedOptions[0];
      if (selecionado && selecionado.value && selecionado.dataset.cursoId !== cursoId) {
        professorSelect.value = "";
      }
    }

    cursoSelect.addEventListener("change", atualizarVinculos);
    atualizarVinculos();
  }
});
