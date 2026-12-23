# ScrapEase Phase 1 — Verified Dataset Report (Actual Downloads & Counts)

## 1. Downloaded Sources & Actual Disk Usage

| Folder | Contents | Actual Disk Size | Status |
|---|---|---|---|
| `backend/datasets/sources/taco` | `annotations.json` (1,500 metadata / 4,784 anns) + **615** downloaded images (0 corrupt) | **2.1 GB** | Stopped at 615/1,500 images to stay within ~2.4 GB cap (full-res Flickr originals average ~3.4 MB/image; remaining 885 images would add ~2.5–3.0 GB). |
| `backend/datasets/sources/trashnet` | `dataset-resized.zip` + **2,527** extracted images (0 corrupt) | **87 MB** | Complete (`cardboard` 403, `glass` 501, `metal` 410, `paper` 594, `plastic` 482, `trash` 137). |
| `backend/datasets/raw_objects` | Converted TACO YOLO11-seg images + polygon labels | **862 MB** | 256 images containing target Stage-1 classes. |
| `backend/datasets/objects` | Prepared Stage-1 `train`/`val`/`test` + `data.yaml` | **862 MB** | `train: 163`, `val: 62`, `test: 31` (`393` polygon seg annotations, `0` duplicates removed). |
| `backend/datasets/raw_materials` | TrashNet + TACO cropped instances | **306 MB** | 3,768 raw crops before deduplication. |
| `backend/datasets/materials` | Prepared Stage-2 `train`/`val`/`test` ImageFolder | **303 MB** | `3,598` kept (`170` near-duplicates removed via `dHash`), `train: 3,227`, `val: 190`, `test: 181`. |

---

## 2. Actual Prepared Class Counts

### Stage 1: Object Detection + Segmentation (`backend/datasets/objects/`)
- `Bottle`: **146**
- `Cardboard box`: **118**
- `Metal can`: **97**
- `Paper sheet`: **28**
- `Battery`: **2** *(severely underrepresented)*
- `Newspaper`: **2** *(severely underrepresented)*
- `Bracelet`: **0** *(missing)*
- `Pen`: **0** *(missing)*
- `Pencil`: **0** *(missing)*
- `Mobile phone`: **0** *(missing)*
- `Circuit board`: **0** *(missing)*
- `Charger`: **0** *(missing)*
- `USB cable`: **0** *(missing)*

### Stage 2: Material Classification (`backend/datasets/materials/`)
- `Plastic`: **1,259**
- `Paper`: **618**
- `Metal`: **549**
- `Glass`: **539**
- `Cardboard`: **475**
- `Unknown` *(from TrashNet `trash`)*: **135**
- `Mixed Material`: **18** *(severely underrepresented)*
- `Organic`: **5** *(severely underrepresented)*

---

## 3. Open Images V7 — Conditional Verification (NOT Downloaded)

Verified directly against `oidv7-class-descriptions-boxable.csv` and `classes-segmentation.txt`:

| Target Class | Open Images V7 MID | Exact Name | BBoxes Available? | Seg Masks Available? | License |
|---|---|---|---|---|---|
| `Pen` | `/m/0k1tl` | `Pen` | Yes | **Yes** | CC BY 4.0 (anns) / CC BY 2.0 (images) |
| `Bottle` | `/m/04dr76w` | `Bottle` | Yes | **Yes** | CC BY 4.0 (anns) / CC BY 2.0 (images) |
| `Mobile phone` | `/m/050k8` | `Mobile phone` | Yes | **Yes** | CC BY 4.0 (anns) / CC BY 2.0 (images) |
| `Cardboard box` | `/m/025dyy` | `Box` | Yes | **Yes** | CC BY 4.0 (anns) / CC BY 2.0 (images) |
| `Metal can` | `/m/02jnhm` | `Tin can` | Yes | **No** (BBoxes only) | CC BY 4.0 (anns) / CC BY 2.0 (images) |

- **Classes NOT in Open Images V7 601 boxable classes:** `Bracelet`, `Pencil`, `Circuit board`, `Charger`, `USB cable`, `Battery`, `Newspaper`.
- **Exact Train/Val/Test Counts & Estimated Download Size:**
  - Full Open Images V7 is **561 GB** (`513 GB` train / `12 GB` val / `36 GB` test).
  - Exact per-MID instance counts require parsing `oidv6-train-annotations-bbox.csv` (~1.1 GB) or querying FiftyOne; a capped FiftyOne export (e.g. 500–1,000 images per class for those 5 MIDs = 2,500–5,000 images) typically requires **~1.5–3.5 GB** on disk.

---

## 4. Visual Inspection & Data Quality Notes
- **Corrupted images:** `0` corrupt in TrashNet (2,527/2,527 valid); `0` corrupt in TACO (615/615 valid).
- **Near-duplicates:** `170` near-duplicate images removed from Stage 2 (`materials`) via `dHash` (`hamming <= 5`).
- **Visual polygon check:** Verified on `backend/datasets/objects/images/train/` — TACO segmentation polygons align tightly with object boundaries (e.g. `Bottle` polygon traced cleanly around bottle contour).
