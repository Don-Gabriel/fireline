# Local check of the briefing model

The question is whether adding the team's Adaption LoRA changes how often the same local model introduces an unsupported digit string. The deterministic simulator supplies the facts. This experiment makes no decisions about a fire.

**Both models passed 40 of 40 cases.** All 80 replies were nonempty and finished before the token limit. Seven base replies used no digits at all. Every adapter reply used digits. The mean number of numeric mentions per reply went from 6.575 to 21.775, counting repetitions. The [paired results](../data/results/student.json) show no improvement in the pass rate. The base already passed every case.

## What is paired

The cases come directly from `scripts/copilot_eval.py` through `situations(40)`. They cover 14 simulated fires on public map sheets, with snapshots at 60, 120 and 180 minutes and seeds starting at 200. The runner rejects duplicate evaluation prompts and exact matches with the teacher training prompts. Related states of one fire are correlated. The check covers this set of cases, with no claim about other languages, real incidents or statistical significance.

Both runs use the same Qwen text weights, chat template, English system rules, prompts, greedy decoding and 256-token limit. The first process starts with no adapter. The second starts with the team's adapter at scale 1. The runner checks the active adapters through the local server before sending any prompts. Each server binds only to the loopback address, runs offline and exits when its run finishes. No inference credits are spent.

The pass condition matches the hosted briefing check. The reply must contain text, and each number recognised by `fireline.briefing.unsupported_numbers` must occur in the incident state. A reply can pass while omitting facts, using the wrong units, attaching a correct number to the wrong fact or writing invented quantities in words. The report counts replies with no digits and replies cut short by the token limit separately. It also gives a stricter count that excludes cut-off passes.

One example shows why this check cannot certify a faithful summary. At minute 120 of the Masinagudi simulation with seed 200, the settlement was 1.8 km south of the fire. The base put the fire south of the settlement. The adapter got the direction right. Both passed because the distance matched.

## Inputs and limits

The original model files and generated text stay under the ignored `outputs/` directory. The desk and ordinary tests have no dependency on them. To repeat this optional experiment, supply the same local files, along with a compatible `llama-server` and `llama-quantize`.

| Input | Identification |
|---|---|
| Public base | `Qwen/Qwen3.5-2B` revision `15852e8c16360a2fea060d615a32b45270f8a8fc` under `outputs/qwen35/` |
| Base safetensors SHA-256 | `aa33250c4fc64891ddfaba3a314fd9542ea371843c387178b425fbcc5ed680b1` |
| Team adapter | `adapter_config.json` and `adapter_model.safetensors` under `outputs/adapter/`, LoRA rank 16, alpha 32 |
| Adapter safetensors SHA-256 | `628e8b3b865999467ad566170593acb3aa5d11fb6f7542c27a877b48ae29d104` |
| Converter | [llama.cpp revision 7eac9b5](https://github.com/ggml-org/llama.cpp/tree/7eac9b583139229f67dffd2c5d50f007d6ced695) under `outputs/student-tools/` |
| Quantiser and runner | Local llama.cpp build `9ff0d7e90` bundled with Ollama |

The adapter metadata names `togethercomputer/Qwen3.5-2B`. This check uses the public Qwen checkpoint available locally. We cannot verify that its weights are byte-identical to the trainer's private copy. To fit the available memory, both variants use the same Q5_K_M quantisation of the text model. The LoRA weights are converted to F16. Scores can differ from a hosted judge or full-precision inference. The comparison isolates the adapter on this particular local base.

## Repeating the run

From the repository root use an environment with `requirements-run.txt`. For the conversion alone, this run used Python 3.11, PyTorch 2.8.0, Transformers 5.27.1, tokenizers 0.23.3, safetensors 0.8.0, sentencepiece 0.2.3, tiktoken 0.14.0 and the converter's bundled `gguf-py`. The optional conversion tools are unnecessary if the two matching GGUF files are already available.

```sh
python outputs/student-tools/convert_hf_to_gguf.py outputs/qwen35 --outtype bf16 --outfile outputs/student-bf16.gguf
llama-quantize outputs/student-bf16.gguf outputs/student-Q5_K_M.gguf Q5_K_M 5
python outputs/student-tools/convert_lora_to_gguf.py --base outputs/qwen35 --outtype f16 --outfile outputs/student-adapter.gguf outputs/adapter
python scripts/student_compat.py
python scripts/student_eval.py --model outputs/student-compat.gguf
```

The converter [concatenates two pairs of matrices by row](https://github.com/ggml-org/llama.cpp/blob/7eac9b583139229f67dffd2c5d50f007d6ced695/conversion/qwen.py). The local runner expects four separate names per linear attention layer. The compatibility script splits the GGUF index at the boundaries between QKV and gate rows and between beta and alpha rows. The 1,427,113,216 bytes of encoded weights had identical SHA-256 before and after this step (`46db42f0ee204558b74f6c4100a58070437341bfe62633cec0814a09bb2a4dc2`). This step applies only to the pinned Q5_K_M file. With a runner that supports the fused layout, skip this step and use the original GGUF. Both local runs used all 24 text layers and ignored the optional extra multi-token prediction layer.

By default the script uses five CPU threads and four parallel slots. Pass `--server` to locate a different executable. The recorded run used `--layers 26` to offload to the GPU. Different versions, hardware, batching and quantisation can change greedy outputs. Compare the engine, GGUF checksums, prompt digest and settings in the result file. Inspect the raw answers in `outputs/student-base.jsonl` and `outputs/student-adapter.jsonl` on the machine that ran the check. An unsuccessful run exits with an error before writing a new summary.
