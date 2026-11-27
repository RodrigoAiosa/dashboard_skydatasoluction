# 🦉 Dashboard de telemetria — skydatasolution.com.br

Painel (Vercel: projeto `dashboard_skydatasoluction`) com os principais indicadores do site da Sky Data Solution, feito em **Python** (função da Vercel) lendo a telemetria gravada no **Supabase** (projeto BD_SKYDATASOLUCTION).

## O que mostra

- **Cards:** visitas, visitantes únicos, tempo médio, tempo ativo, rejeição, rolagem média, uso do Raio-X, diagnósticos enviados, taxa de conversão, % celular, cidades alcançadas e % de aceite de cookies — todos com a variação contra o período anterior.
- **Gráficos:** visitas por dia, funil até o diagnóstico, origem das visitas, aparelhos, navegadores, seções mais vistas, onde as pessoas saem, mapa do Brasil por estado (clique filtra as cidades) e mapa de calor dia × hora.
- **Tabelas:** cliques, diagnósticos enviados, visitas recentes e erros de JavaScript.
- Filtro de 7, 30, 90 dias ou 12 meses e atualização automática a cada 60 segundos.

## Como funciona

```
navegador ──► /api/index.py (Vercel, Python) ──► Supabase RPC painel_resumo(p_dias) ──► tabelas telemetria_*
```

A chave do Supabase fica só no servidor; o navegador nunca a vê. O painel é protegido por senha (cookie assinado, 7 dias).

## Configuração na Vercel

Em **Project Settings → Environment Variables**:

| Variável | Obrigatória | O que é |
|---|---|---|
| `SUPABASE_SECRET_KEY` | sim | Supabase → Project Settings → API Keys → Secret keys (`sb_secret_...`). Também aceita a antiga `SUPABASE_SERVICE_ROLE_KEY` |
| `DASHBOARD_SENHA` | sim | senha para entrar no painel |
| `SUPABASE_URL` | não | padrão: `https://qggvnsoxkjqwsxpfutyi.supabase.co` |

Depois de salvar, faça um **Redeploy**.

## Testar no computador

```bash
PAINEL_EXEMPLO=1 DASHBOARD_SENHA=teste vercel dev
```

Com `PAINEL_EXEMPLO=1` o painel usa os números fictícios de `painel/exemplo.json`.

## Arquivos

- `api/index.py` — rotas, login e busca dos dados
- `painel/painel.html` — o dashboard (Chart.js + mapa SVG do Brasil)
- `painel/login.html` — tela de senha
- `painel/brasil-uf.json` — contorno dos estados (o mesmo do projeto ReclamacaoAnatel)
- `vercel.json` — manda todas as rotas para a função Python
