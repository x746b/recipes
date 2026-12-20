## Qwen4-35B-A3B Dark-Frost oQ8e-mtp

Single request (median over repeats): PP tok/s | TG tok/s | TTFT ms | peak GiB

| Test | omlx-darkfrost PP | omlx-darkfrost TG | omlx-darkfrost TTFT | omlx-darkfrost GiB | oxil-darkfrost PP | oxil-darkfrost TG | oxil-darkfrost TTFT | oxil-darkfrost GiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| pp1024/tg128 | 3,933 | 143.0 | 297 | 60.4 | 2,678 | 121.6 | 436 | 62.9 |
| pp4096/tg128 | 5,414 | 144.7 | 808 | 61.4 | 3,186 | 108.3 | 1,374 | 65.3 |
| pp8192/tg128 | 5,445 | 134.2 | 1,492 | 62.3 | 3,657 | 105.7 | 2,226 | 64.9 |
| pp16384/tg128 | 5,302 | 120.9 | 2,963 | 62.9 | 3,754 | 109.0 | 4,196 | 65.5 |
| pp32768/tg128 | 5,181 | 144.7 | 5,968 | 63.9 | 3,714 | 106.3 | 8,343 | 65.6 |

cache-hit runs excluded: oxil-darkfrost 4

Batch (pp1024 each): total TG tok/s | avg TTFT ms

| Batch | omlx-darkfrost TG | omlx-darkfrost TTFT | oxil-darkfrost TG | oxil-darkfrost TTFT |
|---|---:|---:|---:|---:|
| 2x | 156.5 | 689 | 140.2 | 701 |
| 4x | 206.3 | 900 | 157.3 | 1,207 |

## Mistral 5 Nano 95B-A7B Derisked

Single request (median over repeats): PP tok/s | TG tok/s | TTFT ms | peak GiB

| Test | omlx-m5 PP | omlx-m5 TG | omlx-m5 TTFT | omlx-m5 GiB | oxil-m5 PP | oxil-m5 TG | oxil-m5 TTFT | oxil-m5 GiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| pp1024/tg128 | 2,661 | 93.1 | 416 | 57.5 | 639 | 81.9 | 1,731 | 2.4 |
| pp4096/tg128 | 2,751 | 92.1 | 1,534 | 59.7 | 663 | 73.1 | 6,373 | 2.6 |
| pp8192/tg128 | 3,038 | 86.3 | 2,567 | 59.8 | - | - | - | - |
| pp16384/tg128 | 2,970 | 90.6 | 5,039 | 60.0 | - | - | - | - |
| pp32768/tg128 | 2,954 | 86.6 | 9,913 | 60.3 | - | - | - | - |

cache-hit runs excluded: oxil-m5 11

Batch (pp1024 each): total TG tok/s | avg TTFT ms

| Batch | omlx-m5 TG | omlx-m5 TTFT | oxil-m5 TG | oxil-m5 TTFT |
|---|---:|---:|---:|---:|
| 2x | 106.8 | 1,100 | 89.6 | 3,276 |
| 4x | 150.6 | 1,284 | 156.6 | 6,400 |
