Single request (median over repeats): PP tok/s | TG tok/s | TTFT ms | peak GiB

| Test | omlx PP | omlx TG | omlx TTFT | omlx GiB | splash PP | splash TG | splash TTFT | splash GiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| pp1024/tg128 | 842 | 32.2 | 1,450 | 44.8 | 932 | 58.8 | 1,316 | 0.4 |
| pp4096/tg128 | 824 | 34.0 | 5,167 | 45.7 | 1,045 | 51.0 | 4,076 | 0.3 |
| pp8192/tg128 | 841 | 26.7 | 9,269 | 45.8 | 1,028 | 50.5 | 7,585 | 0.3 |
| pp16384/tg128 | 837 | 24.8 | 17,815 | 45.9 | 1,043 | 46.9 | 14,309 | 0.3 |
| pp32768/tg128 | 796 | 24.0 | 36,455 | 46.3 | 994 | 44.4 | 29,195 | 0.3 |

Batch (pp1024 each): total TG tok/s | avg TTFT ms

| Batch | omlx TG | omlx TTFT | splash TG | splash TTFT |
|---|---:|---:|---:|---:|
| 2x | 32.2 | 3,185 | 76.3 | 2,529 |
| 4x | 51.8 | 5,709 | 91.8 | 4,670 |
