const nomesDias = [
  "Domingo",
  "Segunda-feira",
  "Terça-feira",
  "Quarta-feira",
  "Quinta-feira",
  "Sexta-feira",
  "Sábado",
  "Domingo",
];

atualizar();
setInterval(atualizar, 1000);

function pad(n) {
  return String(n).padStart(2, "0");
}

function atualizar() {
  const agora = new Date(Date.now() - 3 * 60 * 60 * 1000);
  const hhmm = pad(agora.getHours()) + ":" + pad(agora.getMinutes());

  document.getElementById("relogio").textContent = hhmm;
  document.getElementById("dataAtual").textContent =
    nomesDias[agora.getDay()] +
    ", " +
    pad(agora.getDate()) +
    "/" +
    pad(agora.getMonth() + 1) +
    "/" +
    agora.getFullYear();

  // destaca a aula em andamento e apaga as que já acabaram
  document.querySelectorAll("tr[data-inicio]").forEach((linha) => {
    const inicio = linha.dataset.inicio;
    const fim = linha.dataset.fim;
    linha.classList.toggle("agora", hhmm >= inicio && hhmm < fim);
    linha.classList.toggle("encerrada", hhmm >= fim);
  });
}

document.addEventListener("DOMContentLoaded", () => {
  atualizar();
  setInterval(atualizar, 1000);
});
// ===== rolagem automática (para quando a lista não cabe na tela) =====
(function () {
  // ---- ajustes (pode mudar) ----
  const VELOCIDADE = 40; // pixels por segundo (maior = mais rápido)
  const PAUSA = 5000; // ms parado no começo e no fim da lista
  const ATUALIZAR_SEM_ROLAGEM = 60000; // ms entre atualizações se a lista cabe na tela

  // deixa o cabeçalho da tabela fixo logo abaixo da faixa azul
  const topo = document.querySelector(".topo");
  if (topo) {
    document.documentElement.style.setProperty(
      "--topo-h",
      topo.offsetHeight + "px",
    );
  }

  function maximo() {
    return document.documentElement.scrollHeight - window.innerHeight;
  }

  function recarregar() {
    location.reload(); // busca as aulas de novo e volta para o topo
  }

  function iniciar() {
    // cabe na tela: não rola, só atualiza de vez em quando
    if (maximo() <= 2) {
      setTimeout(recarregar, ATUALIZAR_SEM_ROLAGEM);
      return;
    }

    // lista grande: espera, rola até o fim, espera e recarrega
    let posicao = 0;
    let anterior = null;
    window.scrollTo(0, 0);
    setTimeout(() => requestAnimationFrame(passo), PAUSA);

    function passo(agora) {
      if (anterior === null) anterior = agora;
      posicao += ((agora - anterior) / 1000) * VELOCIDADE;
      anterior = agora;

      const fim = maximo();
      if (posicao >= fim) {
        window.scrollTo(0, fim);
        setTimeout(recarregar, PAUSA);
        return;
      }

      window.scrollTo(0, posicao);
      requestAnimationFrame(passo);
    }
  }

  window.addEventListener("load", iniciar);
})();
