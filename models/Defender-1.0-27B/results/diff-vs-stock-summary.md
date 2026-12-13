# Diff vs stock: defender

- candidate: `~/models/blackboxai-org_defender-1.0-27b`
- stock: `~/models/Qwen_Qwen3.8-27B`
- time: 282 s

## Step 1: small files
- chat_template.jinja: identical
- tokenizer_config.json: differs

```diff
--- stock/tokenizer_config.json
+++ candidate/tokenizer_config.json
@@ -1,291 +1,17 @@
 {
- "add_bos_token": false,
  "add_prefix_space": false,
- "added_tokens_decoder": {
-  "248044": {
-   "content": "<|endoftext|>",
-   "lstrip": false,
-   "normalized": false,
-   "rstrip": false,
-   "single_word": false,
-   "special": true
-  },
-  "248045": {
-   "content": "<|im_start|>",
-   "lstrip": false,
-   "normalized": false,
-   "rstrip": false,
-   "single_word": false,
-   "special": true
-  },
-  "248046": {
-   "content": "<|im_end|>",
-   "lstrip": false,
-   "normalized": false,
-   "rstrip": false,
-   "single_word": false,
-   "special": true
-  },
-  "248047": {
-   "content": "<|object_ref_start|>",
-   "lstrip": false,
-   "normalized": false,
-   "rstrip": false,
-   "single_word": false,
-   "special": true
-  },
-  "248048": {
-   "content": "<|object_ref_end|>",
-   "lstrip": false,
-   "normalized": false,
-   "rstrip": false,
-   "single_word": false,
-   "special": true
-  },
-  "248049": {
-   "content": "<|box_start|>",
-   "lstrip": false,
-   "normalized": false,
-   "rstrip": false,
-   "single_word": false,
-   "special": true
-  },
-  "248050": {
-   "content": "<|box_end|>",
-   "lstrip": false,
-   "normalized": false,
-   "rstrip": false,
-   "single_word": false,
-   "special": true
-  },
-  "248051": {
-   "content": "<|quad_start|>",
-   "lstrip": false,
-   "normalized": false,
-   "rstrip": false,
-   "single_word": false,
-   "special": true
-  },
-  "248052": {
-   "content": "<|quad_end|>",
-   "lstrip": false,
-   "normalized": false,
-   "rstrip": false,
-   "single_word": false,
-   "special": true
-  },
-  "248053": {
-   "content": "<|vision_start|>",
-   "lstrip": false,
-   "normalized": false,
-   "rstrip": false,
-   "single_word": false,
-   "special": true
-  },
-  "248054": {
-   "content": "<|vision_end|>",
-   "lstrip": false,
-   "normalized": false,
-   "rstrip": false,
-   "single_word": false,
-   "special": true
-  },
-  "248055": {
-   "content": "<|vision_pad|>",
-   "lstrip": false,
-   "normalized": false,
-   "rstrip": false,
-   "single_word": false,
-   "special": true
-  },
-  "248056": {
-   "content": "<|image_pad|>",
-   "lstrip": false,
-   "normalized": false,
-   "rstrip": false,
-   "single_word": false,
-   "special": true
-  },
-  "248057": {
-   "content": "<|video_pad|>",
-   "lstrip": false,
-   "normalized": false,
-   "rstrip": false,
-   "single_word": false,
-   "special": true
-  },
-  "248058": {
```

- generation_config.json: differs

```diff
--- stock/generation_config.json
+++ candidate/generation_config.json
@@ -9,4 +9,5 @@
  "temperature": 1.0,
  "top_k": 20,
- "top_p": 0.95
+ "top_p": 0.95,
+ "transformers_version": "5.9.0"
 }
```

- config.json: differs

```diff
--- stock/config.json
+++ candidate/config.json
@@ -3,7 +3,11 @@
   "Qwen3_5ForConditionalGeneration"
  ],
+ "bos_token_id": null,
+ "dtype": "bfloat16",
+ "eos_token_id": 248046,
  "image_token_id": 248056,
  "language_model_only": false,
  "model_type": "qwen3_5",
+ "pad_token_id": 248044,
  "text_config": {
   "attention_bias": false,
@@ -93,5 +97,5 @@
   "max_position_embeddings": 262144,
   "model_type": "qwen3_5_text",
-  "mtp_num_hidden_layers": 1,
+  "mtp_num_hidden_layers": 0,
   "mtp_use_dedicated_embeddings": false,
   "num_attention_heads": 24,
@@ -118,9 +122,10 @@
  },
  "tie_word_embeddings": false,
- "transformers_version": "5.8.0.dev0",
+ "transformers_version": "5.9.0",
  "video_token_id": 248057,
  "vision_config": {
   "deepstack_visual_indexes": [],
   "depth": 27,
+  "dtype": "bfloat16",
   "hidden_act": "gelu_pytorch_tanh",
   "hidden_size": 1152,
@@ -128,5 +133,5 @@
   "initializer_range": 0.02,
   "intermediate_size": 4304,
-  "model_type": "qwen3_5",
+  "model_type": "qwen3_5_vision",
   "num_heads": 16,
   "num_position_embeddings": 2304,
```

- processor_config.json: only in candidate
- preprocessor_config.json: only in stock
- tokenizer.json: vocab identical, merges identical, added_tokens identical, normalizer identical, pre_tokenizer identical, post_processor identical, decoder identical, other_model_keys identical
- extra files only in candidate: ['processor_config.json', 'tokenizer.json-original']

## Step 2: tensors
- compared 1184; only in candidate 0; only in stock 15
  - stock-only: ['mtp.fc.weight', 'mtp.layers.0.input_layernorm.weight', 'mtp.layers.0.mlp.down_proj.weight', 'mtp.layers.0.mlp.gate_proj.weight', 'mtp.layers.0.mlp.up_proj.weight', 'mtp.layers.0.post_attention_layernorm.weight', 'mtp.layers.0.self_attn.k_norm.weight', 'mtp.layers.0.self_attn.k_proj.weight', 'mtp.layers.0.self_attn.o_proj.weight', 'mtp.layers.0.self_attn.q_norm.weight', 'mtp.layers.0.self_attn.q_proj.weight', 'mtp.layers.0.self_attn.v_proj.weight', 'mtp.norm.weight', 'mtp.pre_fc_norm_embedding.weight', 'mtp.pre_fc_norm_hidden.weight']
- bit-identical after rounding: 471 tensors
- global rel delta: 6.336e-03

### Most-changed tensors (rel delta)

| tensor | rel delta | equal | top1 | top2 | top8 |
|---|---|---|---|---|---|
| model.language_model.layers.60.linear_attn.in_proj_b.weight | 1.21e-02 | 13.8% | 0.06 | 0.10 | 0.28 |
| model.language_model.layers.50.linear_attn.in_proj_b.weight | 1.21e-02 | 14.3% | 0.06 | 0.10 | 0.30 |
| model.language_model.layers.54.linear_attn.in_proj_b.weight | 1.20e-02 | 14.0% | 0.06 | 0.10 | 0.28 |
| model.language_model.layers.52.linear_attn.in_proj_b.weight | 1.18e-02 | 14.3% | 0.06 | 0.10 | 0.28 |
| model.language_model.layers.49.linear_attn.in_proj_b.weight | 1.18e-02 | 14.7% | 0.06 | 0.11 | 0.31 |
| model.language_model.layers.48.linear_attn.in_proj_b.weight | 1.13e-02 | 15.3% | 0.06 | 0.10 | 0.30 |
| model.language_model.layers.62.linear_attn.in_proj_b.weight | 1.11e-02 | 15.2% | 0.08 | 0.12 | 0.31 |
| model.language_model.layers.53.linear_attn.in_proj_b.weight | 1.09e-02 | 15.6% | 0.06 | 0.11 | 0.28 |
| model.language_model.layers.0.linear_attn.in_proj_b.weight | 1.06e-02 | 15.9% | 0.06 | 0.10 | 0.28 |
| model.language_model.layers.57.linear_attn.in_proj_b.weight | 1.06e-02 | 15.7% | 0.05 | 0.09 | 0.27 |
| model.language_model.layers.0.mlp.up_proj.weight | 1.06e-02 | 16.4% | 0.02 | 0.03 | 0.06 |
| model.language_model.layers.44.linear_attn.in_proj_b.weight | 1.05e-02 | 15.3% | 0.07 | 0.11 | 0.29 |
| model.language_model.layers.49.mlp.gate_proj.weight | 1.03e-02 | 17.0% | 0.03 | 0.05 | 0.10 |
| model.language_model.layers.0.mlp.gate_proj.weight | 1.02e-02 | 16.9% | 0.02 | 0.03 | 0.06 |
| model.language_model.layers.56.linear_attn.in_proj_b.weight | 1.02e-02 | 16.4% | 0.05 | 0.09 | 0.27 |
| model.language_model.layers.45.linear_attn.in_proj_b.weight | 1.02e-02 | 16.0% | 0.05 | 0.10 | 0.28 |
| model.language_model.layers.58.linear_attn.in_proj_b.weight | 1.01e-02 | 16.6% | 0.04 | 0.08 | 0.25 |
| model.language_model.layers.50.mlp.gate_proj.weight | 1.01e-02 | 17.1% | 0.03 | 0.05 | 0.10 |
| model.language_model.layers.46.linear_attn.in_proj_b.weight | 1.00e-02 | 16.7% | 0.06 | 0.10 | 0.29 |
| model.language_model.layers.51.mlp.gate_proj.weight | 1.00e-02 | 17.3% | 0.03 | 0.05 | 0.10 |
| model.language_model.layers.42.linear_attn.in_proj_b.weight | 9.99e-03 | 16.4% | 0.07 | 0.11 | 0.30 |
| model.language_model.layers.1.mlp.up_proj.weight | 9.92e-03 | 17.5% | 0.02 | 0.02 | 0.06 |
| model.language_model.layers.48.mlp.gate_proj.weight | 9.87e-03 | 17.7% | 0.03 | 0.06 | 0.11 |
| model.language_model.layers.61.linear_attn.in_proj_b.weight | 9.84e-03 | 17.3% | 0.07 | 0.10 | 0.28 |
| model.language_model.layers.2.mlp.up_proj.weight | 9.76e-03 | 17.7% | 0.02 | 0.02 | 0.06 |

### Per-layer rel delta (spikes = localised edit)
```
        L0 8.246e-03 ###########################################################
        L1 8.306e-03 ############################################################
        L2 8.158e-03 ##########################################################
        L3 7.956e-03 #########################################################
        L4 8.021e-03 #########################################################
        L5 8.102e-03 ##########################################################
        L6 8.119e-03 ##########################################################
        L7 8.165e-03 ##########################################################
        L8 8.083e-03 ##########################################################
        L9 8.092e-03 ##########################################################
       L10 8.109e-03 ##########################################################
       L11 8.098e-03 ##########################################################
       L12 7.934e-03 #########################################################
       L13 7.951e-03 #########################################################
       L14 7.932e-03 #########################################################
       L15 7.987e-03 #########################################################
       L16 7.865e-03 ########################################################
       L17 7.939e-03 #########################################################
       L18 7.912e-03 #########################################################
       L19 7.970e-03 #########################################################
       L20 7.744e-03 #######################################################
       L21 7.775e-03 ########################################################
       L22 7.855e-03 ########################################################
       L23 7.942e-03 #########################################################
       L24 7.786e-03 ########################################################
       L25 7.629e-03 #######################################################
       L26 7.514e-03 ######################################################
       L27 7.373e-03 #####################################################
       L28 7.299e-03 ####################################################
       L29 7.274e-03 ####################################################
       L30 7.102e-03 ###################################################
       L31 7.076e-03 ###################################################
       L32 7.005e-03 ##################################################
       L33 7.446e-03 #####################################################
       L34 7.245e-03 ####################################################
       L35 7.149e-03 ###################################################
       L36 6.761e-03 ################################################
       L37 6.626e-03 ###############################################
       L38 6.663e-03 ################################################
       L39 6.943e-03 ##################################################
       L40 6.756e-03 ################################################
       L41 6.944e-03 ##################################################
       L42 7.153e-03 ###################################################
       L43 7.421e-03 #####################################################
       L44 7.618e-03 #######################################################
       L45 7.740e-03 #######################################################
       L46 7.774e-03 ########################################################
       L47 7.920e-03 #########################################################
       L48 7.890e-03 ########################################################
       L49 8.239e-03 ###########################################################
       L50 8.144e-03 ##########################################################
       L51 8.149e-03 ##########################################################
       L52 7.916e-03 #########################################################
       L53 7.906e-03 #########################################################
       L54 7.791e-03 ########################################################
       L55 7.777e-03 ########################################################
       L56 7.478e-03 ######################################################
       L57 7.403e-03 #####################################################
       L58 7.258e-03 ####################################################
       L59 7.147e-03 ###################################################
       L60 6.898e-03 #################################################
       L61 6.653e-03 ################################################
       L62 6.499e-03 ##############################################
       L63 6.113e-03 ############################################
```

### Low-rank structure across 2-D tensors (median top2 share)
- median 0.047, p95 0.192, max 0.337 (a dense finetune spreads energy; a rank-1/2 edit sits near 1.0)

### Sub-ULP drift (info, not flagged): 145 small 1-D tensors, 54,080 elements
- equal to stock after BF16 rounding but FP32 low bits moved: normal for trained norms/biases whose updates are below half a BF16 ULP

## Flags (0)
- none
