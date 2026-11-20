# Token lengths (RoBERTa BPE, words + 2 special tokens)

LayoutLMv3 limit: 512. Sliding window needed if > ~2% exceed it (CONTEXT 5.11).
OCR rows use the cached OCR variant `resize1280`.

| view | N | median | p95 | p99 | max | > 512 | % > 512 |
|---|---|---|---|---|---|---|---|
| train GT words | 800 | 48 | 126 | 223 | 296 | 0 | 0.0 |
| train OCR words | 800 | 47 | 126 | 222 | 291 | 0 | 0.0 |
| val GT words | 100 | 46 | 84 | 127 | 153 | 0 | 0.0 |
| val OCR words | 100 | 47 | 87 | 123 | 154 | 0 | 0.0 |
| test GT words | 100 | 48 | 116 | 137 | 175 | 0 | 0.0 |
| test OCR words | 100 | 48 | 114 | 134 | 155 | 0 | 0.0 |
