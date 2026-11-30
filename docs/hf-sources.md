# Hugging Face Hub sources used for the wallet universe

Written 30 Nov 2026, 16:26 IST (UTC+5:30). Reservoir (`Hydromancer/hyperliquid-reservoir`) was already fully ingested (365 fill days, 941,174 unique wallets). This pass searched the Hub for other public Hyperliquid fill, trade, wallet or order-book datasets and kept only address lists that can grow the universe.

## Used in this pass

- **vanshb95/alphayou-hyperliquid-copyability-2026-09-17** (alphayou-copyability-2026-09-17): 100 unique addresses from 1 file(s). CC BY 4.0; frozen 100-wallet snapshot.
- **craftify2221/hyperliquid-builder-liquidation-panel** (builder-liquidation-panel): 496,854 unique addresses from 3 file(s). ODC-BY; account-day panel and account lists. Large monthly av_/dir_ files were not downloaded.
- **ProbioticFarmer/hyperliquid-augmented-copytrading** (probiotic-account-values): 1,651,949 unique addresses from 3 file(s). MIT; three account-value snapshots (first, mid, last published day), not the full 19 GB of daily files.

Together these sources give **1,689,088** unique addresses, of which **864,457** were not already in the fastscan table and **884,738** were not in the Reservoir year list.

## Looked at, not pulled for addresses

- **Hydromancer/hyperliquid-reservoir**: already fully ingested (365 fill days).
- **ironflow/hyperliquid-trades**: README states there are no wallet addresses (CC BY-NC).
- **ironflow/hyperliquid-liquidations**: README states there are no wallet addresses (CC BY-NC).
- **craftify2221/hyperliquid-fills-raw**: about 371 GB (duplicated paths); not pulled in this pass. Account lists were taken from the same author's smaller liquidation panel instead.
- **gionuibk/hyperliquid-node-fills-by-block**: about 114 GB; not pulled in this pass.
- **gionuibk/hyperliquid-node-trades**: about 37 GB public trades; typically no user addresses; not pulled.
- **gionuibk/hyperliquidL2Book-v2**: L2 order book, no wallet universe.
- **QuantFeatures/hyperliquid-features**: market-microstructure features, sample-evaluation licence, no wallet list.
- **asiletto81/hyperliquid**: asset_ctxs (market context), no documented wallet list.
- **GregM/hyperliquid-perp-open-data**: initialized only; no data published yet.
- **ProbioticFarmer/hyperliquid-hip3-dex-copytrading**: tiny three-day sample, March 2025.
- **ProbioticFarmer/hyperliquid-s3-node-orders-copytrading**: tiny three-day sample, March 2025.

## Models
Time-series and tabular models used in the preregistered tests are recorded in `docs/hf-models-prereg.md` and `docs/hf-models-results.md`: TimesFM 2.5 (`google/timesfm-2.5-200m-pytorch`), Chronos-2 (`amazon/chronos-2`), and TabPFN if it could be imported before the run. Moirai was not in the environment and was not added after seeing results.

