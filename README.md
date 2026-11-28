# OfertasTCG Bots

Motor em Python para coleta, validação rigorosa de lojas confiáveis, filtro anti-falsificação, normalização de produtos TCG, geração de links de afiliado e sincronização automática com a API do **OfertasTCG**.

## Estrutura

- `src/ofertastcg_bot/scraper/ml_scraper.py`: coletor Mercado Livre sem OAuth usando `curl_cffi` (`chrome120`), `BeautifulSoup`, delays aleatórios (2–5s) e detecção de verificação anti-bot.
- `src/ofertastcg_bot/affiliate/link_builder.py`: `build_ml_affiliate_url` limpa parâmetros de rastreamento antigos e aplica `matt_tool` / `matt_word` (`ML_AFFILIATE_TAG=antonioryan20230802183657`).
- `src/ofertastcg_bot/filters/`:
  - `anti_junk.py`: descarta "proxy", "réplica", "dourada", "prateada", "personalizada", "lote X cartas", "sem repetidas", "avulsa", usados e pisos anti-falsificação (ex.: Booster Box < R$ 120).
  - `deal_scorer.py`: aprova apenas promoções reais (`>= 15% OFF` com `old_price` visível) ou preço por unidade abaixo do teto de oportunidade (ex.: Pokémon PT-BR `<= R$ 11,50/booster`).
- `src/ofertastcg_bot/classifier/`: classificador TCG + normalizador opcional via LLM (`LLM_API_KEY`) com fallback determinístico.
- `config/curated_offers.yaml`: catálogo curado em produção.
- `src/ofertastcg_bot/stores/`: conectores `curated`, `mercadolivre` (OAuth2 oficial) e `shopee` (Affiliate Open API GraphQL).

## Comandos úteis (Docker na VPS)

```bash
# Rodar suíte de testes unitários
docker compose run --rm -T bot pytest -v

# Simular scraper do Mercado Livre sem publicar
docker compose run --rm -T bot python -m ofertastcg_bot.cli --store ml_scraper --dry-run

# Subir worker agendado a cada 30 min (APScheduler)
docker compose up -d --build
docker compose logs -f --tail=50
```
