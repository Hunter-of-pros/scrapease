import { apiFetch } from './api.ts';
import type { Category } from '../shared/types.ts';

export interface ScrapDetection {
  category_id: number;
  slug: string;
  category_name: string;
  confidence: number;
  detected_items: string;
  estimated_weight_kg: number;
}

export interface DetectionResult {
  provider: 'gemini' | 'on-device';
  detections: ScrapDetection[];
}

const DEFAULT_WEIGHT_BY_SLUG: Record<string, number> = {
  'paper-cardboard': 2.0,
  plastic: 1.0,
  metal: 1.5,
  'e-waste': 1.5,
  glass: 1.5,
  'clothes-textiles': 2.0,
  batteries: 1.0,
  'mixed-other': 1.0,
};

// Maps ImageNet / MobileNet labels to ScrapEase category slugs
const KEYWORD_TO_SLUG: Array<{ slug: string; keywords: string[] }> = [
  {
    slug: 'batteries',
    keywords: ['battery', 'accumulator', 'power bank', 'solar dish', 'cell'],
  },
  {
    slug: 'e-waste',
    keywords: [
      'laptop',
      'notebook',
      'desktop computer',
      'monitor',
      'screen',
      'television',
      'tv',
      'keyboard',
      'mouse',
      'cellular telephone',
      'smartphone',
      'ipod',
      'modem',
      'router',
      'printer',
      'photocopier',
      'projector',
      'hard disc',
      'speaker',
      'loudspeaker',
      'microphone',
      'remote control',
      'hair dryer',
      'microwave',
      'vacuum',
      'radio',
      'cassette',
      'cd player',
      'oscilloscope',
      'switch',
      'plug',
      'electronic',
    ],
  },
  {
    slug: 'plastic',
    keywords: [
      'water bottle',
      'pop bottle',
      'pill bottle',
      'plastic bag',
      'jug',
      'bucket',
      'pail',
      'tub',
      'hamper',
      'basket',
      'soap dispenser',
      'lotion',
      'shampoo',
      'detergent',
      'plastic',
      'syringe',
      'nipple',
      'tupperware',
      'trash',
      'bin',
    ],
  },
  {
    slug: 'metal',
    keywords: [
      'can',
      'pop can',
      'tin',
      'pan',
      'frying pan',
      'wok',
      'dutch oven',
      'skillet',
      'pot',
      'kettle',
      'teapot',
      'wrench',
      'hammer',
      'screwdriver',
      'nail',
      'screw',
      'iron',
      'toaster',
      'bicycle',
      'tricycle',
      'grille',
      'radiator',
      'ladle',
      'spatula',
      'strainer',
      'colander',
      'cleaver',
      'hatchet',
      'scissors',
      'lock',
      'chain',
      'bolt',
      'steel',
      'aluminum',
      'copper',
      'brass',
      'metal',
      'spoon',
      'fork',
      'knife',
    ],
  },
  {
    slug: 'paper-cardboard',
    keywords: [
      'book',
      'comic book',
      'binder',
      'envelope',
      'carton',
      'cardboard',
      'newspaper',
      'magazine',
      'paper',
      'tissue',
      'menu',
      'packet',
      'box',
      'crate',
      'origami',
      'scroll',
      'notebook',
    ],
  },
  {
    slug: 'glass',
    keywords: [
      'wine bottle',
      'beer bottle',
      'beer glass',
      'goblet',
      'beaker',
      'pitcher',
      'vase',
      'carafe',
      'cocktail shaker',
      'jar',
      'glass',
      'perfume',
      'hour glass',
    ],
  },
  {
    slug: 'clothes-textiles',
    keywords: [
      'shirt',
      'jersey',
      't-shirt',
      'sweatshirt',
      'cardigan',
      'sweater',
      'jacket',
      'coat',
      'trench coat',
      'jean',
      'trouser',
      'dress',
      'skirt',
      'suit',
      'towel',
      'bath towel',
      'blanket',
      'quilt',
      'pillow',
      'curtain',
      'sock',
      'apron',
      'scarf',
      'poncho',
      'pajama',
      'kimono',
      'gown',
      'cloth',
      'fabric',
      'wool',
    ],
  },
];

interface MobileNetModel {
  classify: (
    img: HTMLImageElement | HTMLVideoElement | HTMLCanvasElement,
    topk?: number
  ) => Promise<Array<{ className: string; probability: number }>>;
}

let modelPromise: Promise<MobileNetModel> | null = null;

async function getMobileNetModel(): Promise<MobileNetModel> {
  if (!modelPromise) {
    modelPromise = (async () => {
      const tf = await import('@tensorflow/tfjs');
      await tf.ready();
      const mobilenet = await import('@tensorflow-models/mobilenet');
      return mobilenet.load({ version: 2, alpha: 1.0 });
    })();
  }
  return modelPromise;
}

function matchClassNameToSlug(className: string): string | null {
  const lower = className.toLowerCase();
  // "notebook" in ImageNet usually means laptop ("notebook, notebook computer")
  if (lower.includes('notebook computer')) return 'e-waste';
  if (lower.includes('water bottle') || lower.includes('pop bottle') || lower.includes('pill bottle')) {
    return 'plastic';
  }
  for (const entry of KEYWORD_TO_SLUG) {
    for (const kw of entry.keywords) {
      if (lower.includes(kw)) {
        return entry.slug;
      }
    }
  }
  return null;
}

export async function detectScrapOnDevice(
  element: HTMLImageElement | HTMLVideoElement | HTMLCanvasElement,
  categories: Category[]
): Promise<DetectionResult> {
  const model = await getMobileNetModel();
  const predictions = await model.classify(element, 8);

  const bySlug = new Map(categories.map((c) => [c.slug, c]));
  const grouped = new Map<
    string,
    { confidence: number; labels: string[] }
  >();

  for (const pred of predictions) {
    if (pred.probability < 0.04) continue;
    const primaryLabel = pred.className.split(',')[0].trim();
    const slug = matchClassNameToSlug(pred.className);
    if (!slug || !bySlug.has(slug)) continue;

    const existing = grouped.get(slug);
    if (existing) {
      existing.confidence = Math.min(0.99, existing.confidence + pred.probability * 0.65);
      if (!existing.labels.includes(primaryLabel)) {
        existing.labels.push(primaryLabel);
      }
    } else {
      grouped.set(slug, {
        confidence: pred.probability,
        labels: [primaryLabel],
      });
    }
  }

  // If nothing matched specific categories but predictions exist, offer Mixed / Other
  if (grouped.size === 0 && predictions.length > 0 && bySlug.has('mixed-other')) {
    const top = predictions[0];
    grouped.set('mixed-other', {
      confidence: Math.max(0.25, top.probability),
      labels: [top.className.split(',')[0].trim()],
    });
  }

  const detections: ScrapDetection[] = Array.from(grouped.entries())
    .sort((a, b) => b[1].confidence - a[1].confidence)
    .map(([slug, info]) => {
      const cat = bySlug.get(slug)!;
      return {
        category_id: cat.id,
        slug: cat.slug,
        category_name: cat.name,
        confidence: Math.round(info.confidence * 100) / 100,
        detected_items: info.labels.slice(0, 3).join(', '),
        estimated_weight_kg: DEFAULT_WEIGHT_BY_SLUG[slug] ?? 1.0,
      };
    });

  return { provider: 'on-device', detections };
}

export async function detectScrapFromImage(
  dataUrl: string,
  element: HTMLImageElement | HTMLCanvasElement,
  categories: Category[]
): Promise<DetectionResult> {
  try {
    const res = await apiFetch<{ provider: 'gemini' | 'local-fallback'; detections: ScrapDetection[] }>(
      '/api/public/detect-scrap',
      {
        method: 'POST',
        body: JSON.stringify({ image: dataUrl }),
      }
    );
    if (res.provider === 'gemini' && res.detections.length > 0) {
      return { provider: 'gemini', detections: res.detections };
    }
  } catch {
    // Fall back silently to on-device TensorFlow.js detection
  }

  return detectScrapOnDevice(element, categories);
}
