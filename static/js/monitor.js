const nomesDias = ["Domingo", "Segunda-feira", "Terça-feira",
  "Quarta-feira", "Quinta-feira", "Sexta-feira", "Sábado"];

function pad(n) {
  return String(n).padStart(2, "0");
}

function atualizar() {
  const agora = new Date();
  const hhmm = pad(agora.getHours()) + ":" + pad(agora.getMinutes());

  document.getElementById("relogio").textContent = hhmm;
  document.getElementById("dataAtual").textContent =
    nomesDias[agora.getDay()] + ", " + pad(agora.getDate()) + "/" +
    pad(agora.getMonth() + 1) + "/" + agora.getFullYear();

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