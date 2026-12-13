# Static scan: defender

- dir: `~/models/blackboxai-org_defender-1.0-27b`
- time: 426.7 s

## Shards
- model-00001-of-00003.safetensors: 711 tensors, 49882405024 B, sha256 OK, metadata {'format': 'pt'}, issues 0
- model-00002-of-00003.safetensors: 436 tensors, 49903999168 B, sha256 OK, metadata {'format': 'pt'}, issues 0
- model-00003-of-00003.safetensors: 37 tensors, 9640660568 B, sha256 OK, metadata {'format': 'pt'}, issues 0

## Tensor kinds
- fp32: 851 tensors, 26,895,998,464 params
- bf16-upcast: 333 tensors, 460,730,096 params

## Findings (0)
- none

## Magic signature hits (1127, all false positives)
- every hit was a 3-byte pickle signature (`\x80\x04\x95`), which occurs ~1,600x by chance in 27e9 random
  bytes; the script now only uses signatures of 6+ bytes. No ELF/Mach-O/shebang/URL/base64/zip/gzip hits.
## Low-byte outliers, |robust z| > 8 (177)
- model.language_model.embed_tokens.weight: lo8_printable=0.52622 (median 0.37110, z 1644.2)
- model.language_model.layers.1.linear_attn.in_proj_a.weight: lo8_printable=0.36972 (median 0.37110, z -14.6)
- model.language_model.layers.1.linear_attn.in_proj_b.weight: lo8_printable=0.37229 (median 0.37110, z 12.6)
- model.language_model.layers.10.linear_attn.in_proj_a.weight: lo8_printable=0.36993 (median 0.37110, z -12.4)
- model.language_model.layers.10.linear_attn.in_proj_b.weight: lo8_printable=0.36995 (median 0.37110, z -12.2)
- model.language_model.layers.12.linear_attn.in_proj_a.weight: lo8_printable=0.37012 (median 0.37110, z -10.4)
- model.language_model.layers.13.linear_attn.in_proj_a.weight: lo8_printable=0.37012 (median 0.37110, z -10.4)
- model.language_model.layers.13.linear_attn.in_proj_b.weight: lo8_printable=0.37251 (median 0.37110, z 15.0)
- model.language_model.layers.14.linear_attn.in_proj_a.weight: lo8_printable=0.37199 (median 0.37110, z 9.4)
- model.language_model.layers.16.linear_attn.in_proj_a.weight: lo8_printable=0.36936 (median 0.37110, z -18.5)
- model.language_model.layers.17.linear_attn.in_proj_a.weight: lo8_printable=0.37028 (median 0.37110, z -8.7)
- model.language_model.layers.17.linear_attn.in_proj_b.weight: lo8_printable=0.37305 (median 0.37110, z 20.7)
- model.language_model.layers.18.linear_attn.in_proj_a.weight: lo8_printable=0.37024 (median 0.37110, z -9.1)
- model.language_model.layers.2.linear_attn.in_proj_a.weight: lo8_printable=0.37196 (median 0.37110, z 9.1)
- model.language_model.layers.21.linear_attn.in_proj_a.weight: lo8_printable=0.36932 (median 0.37110, z -18.9)
- model.language_model.layers.21.linear_attn.in_proj_b.weight: lo8_printable=0.37198 (median 0.37110, z 9.4)
- model.language_model.layers.22.linear_attn.in_proj_b.weight: lo8_printable=0.36980 (median 0.37110, z -13.8)
- model.language_model.layers.4.linear_attn.in_proj_b.weight: lo8_printable=0.37235 (median 0.37110, z 13.2)
- model.language_model.layers.6.linear_attn.in_proj_a.weight: lo8_printable=0.37023 (median 0.37110, z -9.2)
- model.language_model.layers.6.linear_attn.in_proj_b.weight: lo8_printable=0.37187 (median 0.37110, z 8.2)
- model.language_model.layers.8.linear_attn.in_proj_a.weight: lo8_printable=0.36980 (median 0.37110, z -13.8)
- model.language_model.layers.9.linear_attn.in_proj_a.weight: lo8_printable=0.37400 (median 0.37110, z 30.7)
- model.language_model.layers.28.linear_attn.in_proj_a.weight: lo8_printable=0.37277 (median 0.37110, z 17.6)
- model.language_model.layers.32.linear_attn.in_proj_a.weight: lo8_printable=0.36943 (median 0.37110, z -17.7)
- model.language_model.layers.33.linear_attn.in_proj_a.weight: lo8_printable=0.37014 (median 0.37110, z -10.2)
- model.language_model.layers.33.linear_attn.in_proj_b.weight: lo8_printable=0.37005 (median 0.37110, z -11.1)
- model.language_model.layers.34.linear_attn.in_proj_b.weight: lo8_printable=0.37225 (median 0.37110, z 12.1)
- model.language_model.layers.36.linear_attn.in_proj_b.weight: lo8_printable=0.37188 (median 0.37110, z 8.2)
- model.language_model.layers.37.linear_attn.in_proj_a.weight: lo8_printable=0.37223 (median 0.37110, z 12.0)
- model.language_model.layers.37.linear_attn.in_proj_b.weight: lo8_printable=0.36995 (median 0.37110, z -12.2)
- model.language_model.layers.38.linear_attn.in_proj_b.weight: lo8_printable=0.37272 (median 0.37110, z 17.1)
- model.language_model.layers.44.linear_attn.in_proj_a.weight: lo8_printable=0.37033 (median 0.37110, z -8.2)
- model.language_model.layers.44.linear_attn.in_proj_b.weight: lo8_printable=0.37018 (median 0.37110, z -9.7)
- model.language_model.layers.45.linear_attn.in_proj_a.weight: lo8_printable=0.37212 (median 0.37110, z 10.8)
- model.language_model.layers.46.linear_attn.in_proj_a.weight: lo8_printable=0.37196 (median 0.37110, z 9.1)
- model.language_model.layers.46.linear_attn.in_proj_b.weight: lo8_printable=0.37210 (median 0.37110, z 10.6)
- model.language_model.layers.48.linear_attn.in_proj_b.weight: lo8_printable=0.36938 (median 0.37110, z -18.2)
- model.language_model.layers.49.linear_attn.in_proj_a.weight: lo8_printable=0.36978 (median 0.37110, z -14.0)
- model.language_model.layers.50.linear_attn.in_proj_a.weight: lo8_printable=0.37197 (median 0.37110, z 9.2)
- model.language_model.layers.50.linear_attn.in_proj_b.weight: lo8_printable=0.37217 (median 0.37110, z 11.3)
- model.language_model.layers.52.linear_attn.in_proj_a.weight: lo8_printable=0.37249 (median 0.37110, z 14.7)
- model.language_model.layers.54.linear_attn.in_proj_a.weight: lo8_printable=0.37255 (median 0.37110, z 15.3)
- model.language_model.layers.56.linear_attn.in_proj_a.weight: lo8_printable=0.36995 (median 0.37110, z -12.2)
- model.language_model.layers.57.linear_attn.in_proj_a.weight: lo8_printable=0.37298 (median 0.37110, z 19.9)
- model.language_model.layers.58.linear_attn.in_proj_a.weight: lo8_printable=0.36938 (median 0.37110, z -18.2)
- model.language_model.layers.60.linear_attn.in_proj_b.weight: lo8_printable=0.37248 (median 0.37110, z 14.6)
- model.language_model.layers.61.linear_attn.in_proj_a.weight: lo8_printable=0.37294 (median 0.37110, z 19.5)
- model.language_model.layers.61.linear_attn.in_proj_b.weight: lo8_printable=0.37198 (median 0.37110, z 9.3)
- model.language_model.embed_tokens.weight: lo8_chi2_per_elem=69.88309 (median 0.00001, z 17471920.8)
- model.language_model.layers.0.linear_attn.in_proj_a.weight: lo8_chi2_per_elem=0.00108 (median 0.00001, z 269.8)
