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
    const selectFerias = document.getElementById("curso_tem_ferias");
    const feriasInicio = document.getElementById("curso_ferias_inicio");
    const feriasFim = document.getElementById("curso_ferias_fim");

    function atualizarCamposFerias() {
      if (!selectFerias || !feriasInicio || !feriasFim) return;
      const habilitar = selectFerias.value === "1";
      feriasInicio.disabled = !habilitar;
      feriasFim.disabled = !habilitar;
      feriasInicio.required = habilitar;
      feriasFim.required = habilitar;
      if (!habilitar) {
        feriasInicio.value = "";
        feriasFim.value = "";
      }
    }

    selectFerias?.addEventListener("change", atualizarCamposFerias);
    atualizarCamposFerias();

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
        if (campo("data_inicio")) campo("data_inicio").value = botao.dataset.dataInicio || "";
        if (campo("data_fim")) campo("data_fim").value = botao.dataset.dataFim || "";
        if (selectFerias) {
          selectFerias.value = botao.dataset.temFerias === "1" ? "1" : "0";
          atualizarCamposFerias();
          if (selectFerias.value === "1") {
            feriasInicio.value = botao.dataset.feriasInicio || "";
            feriasFim.value = botao.dataset.feriasFim || "";
          }
        }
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
      atualizarCamposFerias();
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
        if (campo("data_inicio")) campo("data_inicio").value = botao.dataset.dataInicio || "";
        if (campo("data_fim")) campo("data_fim").value = botao.dataset.dataFim || "";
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
    const seletorProfessorAula = document.getElementById("aulaProfessorSelect");
    const infoTurnoProfessor = document.getElementById("infoTurnoProfessor");
    const inicioAulaInput = campo("inicio");
    const fimAulaInput = campo("fim");

    function atualizarInfoTurnoProfessor() {
      if (!seletorProfessorAula || !infoTurnoProfessor) return;

      const opcao = seletorProfessorAula.selectedOptions[0];
      infoTurnoProfessor.classList.remove("aviso-turno-ok", "aviso-turno-alerta");

      if (!opcao || !opcao.value) {
        infoTurnoProfessor.hidden = true;
        infoTurnoProfessor.textContent = "";
        return;
      }

      const { categoria, turnoNome, turnoInicio, turnoFim } = opcao.dataset;
      const inicio = inicioAulaInput?.value || "";
      const fim = fimAulaInput?.value || "";

      if (!turnoInicio || !turnoFim) {
        if (categoria) {
          infoTurnoProfessor.hidden = false;
          infoTurnoProfessor.classList.add("aviso-turno-ok");
          infoTurnoProfessor.textContent = `Categoria do professor: ${categoria}.`;
        } else {
          infoTurnoProfessor.hidden = true;
          infoTurnoProfessor.textContent = "";
        }
        return;
      }

      infoTurnoProfessor.hidden = false;
      const resumoTurno = `Turno do professor: ${turnoNome} (${turnoInicio} às ${turnoFim}).`;

      if (inicio && fim && fim > inicio && (inicio < turnoInicio || fim > turnoFim)) {
        infoTurnoProfessor.classList.add("aviso-turno-alerta");
        infoTurnoProfessor.textContent = `${resumoTurno} Atenção: a aula (${inicio} às ${fim}) está fora do turno; caso não haja outra aula, a horatividade será exibida até o fim do turno (${turnoFim}).`;
      } else if (inicio && !fim && (inicio < turnoInicio || inicio >= turnoFim)) {
        infoTurnoProfessor.classList.add("aviso-turno-alerta");
        infoTurnoProfessor.textContent = `${resumoTurno} Atenção: o horário inicial (${inicio}) está fora do turno.`;
      } else if (inicio && fim && fim > inicio) {
        infoTurnoProfessor.classList.add("aviso-turno-ok");
        infoTurnoProfessor.textContent = `${resumoTurno} Horário dentro do turno.`;
      } else {
        infoTurnoProfessor.classList.add("aviso-turno-ok");
        infoTurnoProfessor.textContent = resumoTurno;
      }
    }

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
      atualizarInfoTurnoProfessor();
      formularioAula.scrollIntoView({ behavior: "smooth", block: "center" });
    }

    document.querySelectorAll(".btn-editar-aula").forEach((botao) => {
      botao.addEventListener("click", () => carregarEdicao(botao));
    });

    seletorProfessorAula?.addEventListener("change", atualizarInfoTurnoProfessor);
    inicioAulaInput?.addEventListener("input", atualizarInfoTurnoProfessor);
    fimAulaInput?.addEventListener("input", atualizarInfoTurnoProfessor);

    if (cancelar) {
      cancelar.addEventListener("click", () => {
        formularioAula.reset();
        formularioAula.action = formularioAula.dataset.novaUrl;
        titulo.textContent = "Nova aula";
        salvar.textContent = "Salvar aula";
        cancelar.hidden = true;
        atualizarInfoTurnoProfessor();
      });
    }

    const idEdicao = new URLSearchParams(window.location.search).get("editar_id");
    if (idEdicao) {
      const botao = document.querySelector(
        `.btn-editar-aula[data-aula-id="${idEdicao}"]`
      );
      if (botao) carregarEdicao(botao);
    }

    atualizarInfoTurnoProfessor();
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
  const semUcs = document.getElementById("semUcs");
  const formAssociarUcs = document.getElementById("formAssociarUcs");

  if (cursoSelect && professorSelect) {
    function atualizarVinculos() {
      const cursoId = cursoSelect.value;

      Array.from(professorSelect.options).forEach((opcao) => {
        if (!opcao.value) return;

        const cursosDoProfessor = (opcao.dataset.cursoIds || "")
          .split(",")
          .map((id) => id.trim())
          .filter((id) => id !== "");

        const mostrar =
          cursoId !== "" && cursosDoProfessor.includes(cursoId);

        opcao.hidden = !mostrar;
        opcao.disabled = !mostrar;
      });

      professorSelect.value = "";

      let visiveis = 0;
      opcoesUc.forEach((opcao) => {
        const pertenceAoCurso =
          cursoId !== "" && opcao.dataset.cursoId === cursoId;

        opcao.style.setProperty(
          "display",
          pertenceAoCurso ? "block" : "none",
          "important"
        );

        if (pertenceAoCurso) {
          visiveis += 1;
        } else {
          const checkbox = opcao.querySelector('input[type="checkbox"]');
          if (checkbox) checkbox.checked = false;
        }
      });

      if (semUcs) {
        semUcs.style.display =
          cursoId !== "" && visiveis === 0 ? "block" : "none";
      }
    }

    cursoSelect.addEventListener("change", atualizarVinculos);
    atualizarVinculos();
  }

  if (formAssociarUcs && cursoSelect && professorSelect) {
    formAssociarUcs.addEventListener("submit", (event) => {
      if (!cursoSelect.value || !professorSelect.value) {
        event.preventDefault();
        window.alert("Selecione o curso e o professor.");
        return;
      }

      const marcouUc =
        formAssociarUcs.querySelectorAll('input[name="uc_ids"]:checked').length > 0;

      if (!marcouUc) {
        event.preventDefault();
        window.alert("Marque pelo menos uma UC do curso.");
      }
    });
  }

  // Alternar campos do filtro de período na página Horário dos professores.
  const tipoPeriodoSelect = document.getElementById("tipoPeriodoSelect");
  const formPdfPeriodo = document.getElementById("formPdfPeriodo");
  if (tipoPeriodoSelect && formPdfPeriodo) {
    const grupos = formPdfPeriodo.querySelectorAll(".campo-periodo-grupo");

    function atualizarCamposPeriodo() {
      const tipo = tipoPeriodoSelect.value;
      grupos.forEach((grupo) => {
        const ativo = (grupo.dataset.tipos || "").split(",").includes(tipo);
        grupo.hidden = !ativo;
        grupo.querySelectorAll("input").forEach((inp) => {
          inp.disabled = !ativo;
          inp.required = ativo;
        });
      });
    }

    tipoPeriodoSelect.addEventListener("change", atualizarCamposPeriodo);
    atualizarCamposPeriodo();
  }
});

function editarProfessor(id, nome, categoria, cursoIds) {
  const formulario = document.getElementById("formProfessor");
  if (!formulario) return;

  formulario.action = formulario.dataset.editarUrl.replace("999999", id);

  document.getElementById("profNome").value = nome;
  const selectCategoria = document.getElementById("profCategoria");
  const valorCategoria = categoria || "";
  selectCategoria.value = valorCategoria;
  if (valorCategoria && selectCategoria.value !== valorCategoria) {
    const opcaoCompativel = Array.from(selectCategoria.options).find((opcao) =>
      opcao.value.startsWith(`${valorCategoria} (`)
    );
    if (opcaoCompativel) {
      selectCategoria.value = opcaoCompativel.value;
    }
  }

  const ids = String(cursoIds || "")
    .split(",")
    .map((x) => x.trim())
    .filter((x) => x !== "");

  formulario
    .querySelectorAll('input[name="curso_ids"]')
    .forEach((cb) => {
      cb.checked = ids.includes(cb.value);
    });

  document.getElementById("tituloFormulario").textContent = "Editar professor";
  document.getElementById("botaoProfessor").textContent = "Salvar alterações";
  document.getElementById("botaoCancelar").style.display = "inline-block";

  formulario.scrollIntoView({ behavior: "smooth" });
}

function cancelarEdicao() {
  const formulario = document.getElementById("formProfessor");
  if (!formulario) return;

  formulario.action = formulario.dataset.novoUrl || formulario.action;
  formulario.reset();

  document.getElementById("tituloFormulario").textContent = "Novo professor";
  document.getElementById("botaoProfessor").textContent = "Salvar professor";
  document.getElementById("botaoCancelar").style.display = "none";
}
