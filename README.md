# Relatório interativo de logs

Aplicação em **Streamlit** (Python) que lê um arquivo de logs compactado (`.gz`, formato JSON Lines) com cerca de 2 milhões de eventos de um e-commerce e monta um relatório interativo com filtros.

## O que o relatório mostra

- **Visão geral:** eventos ao longo do tempo, por serviço, nível, status HTTP, país e tipo de evento.
- **Desempenho:** latência por serviço (média, p50, p95, p99), rotas mais lentas e distribuição de latência.
- **Segurança:** eventos do WAF, IPs e rotas mais atacadas, user agents suspeitos e rotas de login.
- **Checkout:** funil de compra, pedidos rejeitados, eventos de falha e pedidos por hora.
- **Buscar / dados:** rastreamento de um `trace_id`, `order_id` ou `user_id`.

Filtros na barra lateral: período, nível, serviço, país e evento.

## Como rodar

1. Instale o Python 3.10 ou superior.
2. Instale as dependências:

```bash
pip install -r requirements.txt
```

3. Coloque o arquivo de logs (`LOG 2MI.gz`) na **mesma pasta** do `app.py`. O arquivo não está no repositório por ser grande demais para o GitHub.
4. Execute:

```bash
python -m streamlit run app.py
```

5. No navegador, clique em **"Processar arquivo de logs"**. Na primeira execução o app lê o `.gz` e cria um cache (`logs_cache.parquet`), o que leva alguns minutos. Nas próximas execuções ele abre direto.

Para reprocessar os logs, use o botão **"Reprocessar arquivo"** na barra lateral.

## Formato esperado dos logs

Uma linha JSON por evento, com campos como `timestamp`, `level`, `service`, `host`, `trace_id`, `client_ip`, `country`, `method`, `route`, `status`, `duration_ms`, `user_id`, `event`, `order_id`, `order_value` e `user_agent`.
