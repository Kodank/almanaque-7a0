# Coleta das competições de clubes

O almanaque lê a Copa em `explorer/data.js`. As outras competições ficam em `explorer/data/<competicao>.js` e só são baixadas quando alguém abre aquela competição.

## Rodar de novo

```bash
pip install curl_cffi
python3 scripts/coletar_competicoes.py
```

Para atualizar uma competição só:

```bash
python3 scripts/coletar_competicoes.py --competicao brasileirao
```

O HTML baixado fica em `scripts/.cache-7a0/` para retomar uma coleta interrompida. Use `--sem-cache` para buscar tudo de novo. `--pausa 0.5` aumenta o intervalo entre pedidos.

O site pode responder 403 do Cloudflare. O script personifica um navegador, pede as páginas em português e tenta de novo. Se ainda falhar, espere um pouco e rode outra vez: o cache evita repetir o que já veio.

## O que entra nos arquivos

Cada competição vira `window.S70C["id"]` com clubes, temporadas, elencos e jogadores.

- A temporada tem identificador em texto (`2025-26`, `1967-taca-brasil`, `2025-liga-profesional-clausura`) e o ano numérico.
- O clube usa o slug da página (`barcelona`, `bayern-munich`), porque a sigla se repete.
- Cada elenco guarda colocação, média do time, nome e nota do destaque, e o link da página original.
- As páginas públicas de clube não trazem a nota de cada jogador. Nesse caso o jogador fica sem o campo `o`.

No fim, o script grava `explorer/data/competicoes.js` e `scripts/ultima-coleta.json` com as contagens.

O jogo anônimo lista mais elencos do que as páginas de temporada. Depois da coleta:

```bash
python3 scripts/completar_elencos_do_jogo.py
```

Esse passo lê o manifesto público do jogo e os arquivos `/squads/<competicao>/<slug>.json`. Entram nome, posição, camisa e lenda. A força nesses arquivos vem ofuscada e não é importada.

## Índice de jogadores

```bash
python3 scripts/gerar_jogadores.py
```

Gera `explorer/data/jogadores.js` com a identidade de cada jogador entre a Copa e as competições de clube. O relatório de casos duvidosos fica em `scripts/jogadores-relatorio.json`.

## Notas importadas de um CSV

```bash
python3 scripts/importar_notas.py --competicao brasileirao --csv scripts/notas/brasileirao.csv
```

O CSV tem as colunas `clube,temporada,jogador,camisa,posicao,nota,id`. O clube casa pelo slug no fim do `id`, porque o nome pode vir em inglês. A temporada pode ser `2025` ou `1985-86`. Se o mesmo ano tiver mais de um torneio, o torneio do `id` escolhe qual. O importador casa cada linha com o jogador do almanaque pelo elenco e pelo nome, usando camisa e posição só para desempate. Nome e posição do repositório ficam como estão. A conferência com `mx`, `destaque` e `avg` vai para `scripts/notas/<competicao>-conferencia.json`.

## Notas lidas na tela

```bash
python3 scripts/coletar_notas_livre.py --validar
```

O script abre o modo livre num navegador visível e confere Flamengo 2025: Arrascaeta 94 no Brasileirão e 92 na Libertadores. Ele só grava nota que apareceu no card. Se a página pedir verificação, responder 403 ou não carregar os elencos, ele para.
