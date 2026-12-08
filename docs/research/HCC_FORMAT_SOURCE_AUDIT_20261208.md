# HCC Format Source Audit

Date: 2026-12-08
Status: SOURCE AUDIT — FORMAT REMAINS UNRESOLVED
Related contract: `docs/research/HCC_INDEPENDENT_PARSER_CONTRACT_20261208.md`

## 1. Authoritative MetaQuotes documentation

MetaQuotes documents that:
- `.hcc` files store one-minute bars for a symbol, with one file per year;
- the terminal uses HCC as an intermediate data source for building timeframe cache files (`.hc`);
- HCC is an internal storage format and is **not intended for direct access**.

Sources:
- MetaTrader 5 terminal file structure: https://www.metatrader5.com/en/terminal/help/start_advanced/structure
- MQL5 timeseries storage technical article: https://www.mql5.com/en/book/applications/timeseries/timeseries_storage_tech
- MQL5 reference — organizing data access: https://www.mql5.com/en/docs/series/timeseries_access

The MQL5 reference explains that data received from the trade server is unpacked and saved in HCC intermediate format, and that direct access to the terminal database is not the supported API. It does not publish the binary header, block-index, or record structure.

A 2016 MQL5 forum answer by a moderator describes HCC as proprietary and not publicly documented:
https://www.mql5.com/en/forum/76840

**Conclusion:** MetaQuotes confirms the file's purpose and M1/year organization, but does not confirm the reverse-engineered byte layout. Official documentation cannot be used to bless the 502-byte header, index offsets, or 60-byte record stride.

## 2. Reverse-engineered third-party implementation inspected

Repository: https://github.com/hungpixiwork/hcc-reader
File: https://github.com/hungpixiwork/hcc-reader/blob/main/hcc_reader/hcc_parser.py
Inspected file blob SHA: `df31e74387540c3a5bc354e93297a5c69e2f9b7c`

The implementation claims a format for MT5 Build 4620+:
- header size 502 bytes / `0x1F6`;
- UTF-16LE copyright, type, and symbol strings at fixed offsets;
- a variable-length block directory "around" `0xE4`;
- 60-byte records containing timestamp, four float64 OHLC values, int64 tick volume, int32 spread, and int32 real volume.

These are third-party reverse-engineering claims, not official format specifications. The implementation does not decode or validate the stated block directory. Its record finder instead scans byte-by-byte for plausible timestamps/prices, requires a plausible following timestamp to establish a record start, reads contiguous 60-byte records until a timestamp/price break, then sorts by timestamp and removes duplicates.

The source code therefore independently explains the previously observed failure modes:
- record-like data outside a declared block can be accepted by the byte scanner;
- the OHLC predicate is permissive and does not enforce the conventional High/Low enclosure of Open and Close;
- non-monotonic chronology can be hidden by final sorting;
- a one-record block cannot satisfy the "verify next record" start condition;
- block boundaries are not derived from a parsed index.

## 3. Record-width arithmetic

The listed fields total:
- timestamp: 8 bytes
- Open/High/Low/Close: 4 × 8 = 32 bytes
- tick volume: 8 bytes
- spread: 4 bytes
- real volume: 4 bytes

Total declared field width = 56 bytes.

The implementation increments the record position by 60 bytes. The remaining 4 bytes have no interpretation in the inspected source. This discrepancy is **unresolved**. It may be a reserved field, alignment, padding, an omitted field, or a mistaken stride claim; no choice is justified by current evidence.

## 4. Decision

- Keep 502-byte header and 60-byte stride as hypotheses only.
- Do not use the third-party parser as an extractor.
- Do not copy its byte-scanning strategy into the independent parser.
- Do not infer the meaning of the 4-byte gap.
- The approximate index location `0xE4` is not a usable index specification.
- The next research action is to obtain multiple already-authorized known-good HCC samples and corresponding independent MT5 API/export records, then test candidate header/index/record hypotheses without reading the live locked file.
- If no sufficiently authoritative or corroborated evidence can establish the index and record boundaries, stop the direct HCC parser effort and use the supported MT5 history API/export route instead.

## 5. Safe data path alternative

MetaQuotes exposes supported timeseries APIs through MQL5 and the MetaTrader5 Python package. For reproducible research, a controlled read-only export from a stable terminal snapshot can be used as a reference or primary acquisition path, with explicit symbol, timeframe, time range, UTC/server-time mapping, gap policy, source identity, and content hash.

This is not permission to access the currently locked live `2026.hcc` file. Any local export or copy operation remains a separately authorized step and must not interrupt MT5 or the Runner.
