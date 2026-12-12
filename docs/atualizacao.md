# Atualizacao

## Aplicado automaticamente
- modulos prefeitura, saude, busca, yt_api, schema_extra
- router main_update com todos os endpoints novos
- tabelas achados, pronto, prefs, yt_keys, mcp_tokens
- tools semana/dia e crons
- office.publish passa a estocar no Amaze

## Manual
1. `mobile/`: importar os modulos JS e incluir os blocos HTML das telas Amaze,
   Prefeitura, Saude, Busca e Chaves.
2. `MCP_TOKEN` no .env (gere com `openssl rand -hex 24`).
3. Criar os servicos de cron semana e dia no Railway (railway.semana.json / railway.dia.json).
4. Rodar `tools/fumaca.py` e `tools/fumaca_remoto.py`.

## Ordem
1. backup do banco
2. aplicar
3. fumaça
4. um job real com MODO_SECO=1
