# OfertasTCG Bots

Motor em Python para coleta, validação rigorosa de lojas confiáveis, classificação de produtos TCG, geração de links de afiliado e sincronização automática com a API do **OfertasTCG**.

## Estrutura

- `config/curated_offers.yaml`: catálogo curado inicial (funciona sem depender de aprovação nos programas de afiliado).
- `config/trusted_sellers.yaml`: whitelist e regras mínimas de reputação por marketplace (Loja Oficial, MercadoLíder Platinum/Gold 5_green, Shopee Mall/Indicado >= 4.8).
- `config/tcg_rules.yaml`: filtros anti-lixo (`lote de cartas`, `proxy`, `usado`, etc.), tetos de R$/unidade e queries oficiais por jogo.
- `src/ofertastcg_bot/stores/`: conectores `curated`, `mercadolivre` (API Oficial OAuth2) e `shopee` (Affiliate Open API GraphQL).

## Comandos úteis (Docker na VPS)

```bash
# Rodar suíte de testes unitários
docker compose run --rm bot pytest -v

# Simular execução sem publicar (dry-run)
docker compose run --rm bot python -m ofertastcg_bot.cli --store curated --dry-run

# Publicar ofertas curadas iniciais
docker compose run --rm bot python -m ofertastcg_bot.cli --store curated

# Quando liberar ML / Shopee no .env:
# 1) Desative as ofertas curadas iniciais sem apagar histórico:
docker compose run --rm bot python -m ofertastcg_bot.cli --deactivate-source curated
# 2) Suba o daemon 24/7 com ENABLE_MERCADOLIVRE=true / ENABLE_SHOPEE=true:
docker compose up -d --build
```
