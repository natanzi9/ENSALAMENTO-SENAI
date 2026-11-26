# Sistema de Ensalamento SENAI (só visual)

Só para mostrar como as telas ficam. O Flask apenas abre as páginas:
não tem login de verdade, nem banco de dados, nem regras. Os botões
de salvar não fazem nada, e todos os dados são de exemplo.

## Como rodar

1. Instale o Flask:   pip install -r requirements.txt
2. Rode:              python app.py
3. Abra no navegador: http://127.0.0.1:5000

## Arquivos

    app.py            -> só diz qual página abre em cada endereço
    templates/        -> as páginas HTML (os dados de exemplo estão escritos nelas)
    static/style.css  -> as cores e o visual

## Endereços

    /               login (botão Entrar leva ao sistema)
    /cursos         cursos e UCs
    /professores    professores
    /salas          salas, dias e horários
    /relatorio      relatório completo (tudo)
    /monitor        painel da TV (só as aulas de hoje)
