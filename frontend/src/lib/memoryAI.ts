
import { pipeline } from "@huggingface/transformers";
import { supabase } from "./supabase";

const MODEL_NAME = "Xenova/all-MiniLM-L6-v2";

const WHOLE_JOURNAL_THRESHOLD = 0.35;
const SEGMENT_THRESHOLD = 0.38;
const MAX_CONNECTIONS = 3;
const MATCHES_PER_SEARCH = 8;
const MAX_SEGMENTS = 8;

type Connection = {
  id: string;
  title: string | null;
  content: string;
  memory_date: string;
  similarity: number;
  matched_from: string;
  matched_text: string;
};

type EmbeddingOutput = {
  data: Float32Array;
};

type EmbeddingExtractor = (
  text: string,
  options: {
    pooling: "mean";
    normalize: true;
  }
) => Promise<EmbeddingOutput>;

type MatchRow = {
  id: string;
  title: string | null;
  content: string;
  memory_date: string;
  similarity: number | string;
};

let extractorPromise: Promise<EmbeddingExtractor> | null = null;

async function getExtractor(): Promise<EmbeddingExtractor> {
  if (!extractorPromise) {
    extractorPromise = pipeline(
      "feature-extraction",
      MODEL_NAME,
      { dtype: "fp32" }
    )
      .then(
        (extractor) =>
          extractor as unknown as EmbeddingExtractor
      )
      .catch((error) => {
        extractorPromise = null;
        throw error;
      });
  }

  return extractorPromise;
}

export async function createEmbedding(
  text: string
): Promise<number[]> {
  const extractor = await getExtractor();

  const output = await extractor(text, {
    pooling: "mean",
    normalize: true,
  });

  return Array.from(output.data);
}

export function createSearchSegments(
  content: string
): string[] {
  const cleaned = content.replace(/\s+/g, " ").trim();

  if (!cleaned) return [];

  const sentences = cleaned
    .split(/(?<=[.!?])\s+/)
    .map((sentence) => sentence.trim())
    .filter(Boolean);

  const segments: string[] = [];

  for (const sentence of sentences) {
    if (sentence.split(/\s+/).length >= 5) {
      segments.push(sentence);
    }
  }

  if (sentences.length > 1) {
    for (
      let index = 0;
      index < sentences.length - 1;
      index++
    ) {
      const combined =
        `${sentences[index]} ${sentences[index + 1]}`.trim();

      if (combined.split(/\s+/).length >= 8) {
        segments.push(combined);
      }
    }
  }

  const seen = new Set<string>();

  return segments
    .filter((segment) => {
      const normalized = segment.toLowerCase().trim();

      if (seen.has(normalized)) return false;

      seen.add(normalized);
      return true;
    })
    .slice(0, MAX_SEGMENTS);
}

async function searchPastMemories(
  userId: string,
  text: string,
  beforeDate: string,
  threshold: number,
  sourceType: string
): Promise<Connection[]> {
  const embedding = await createEmbedding(text);

  const { data, error } = await supabase.rpc(
    "match_memories",
    {
      query_embedding: `[${embedding.join(",")}]`,
      match_user_id: userId,
      before_date: beforeDate,
      match_count: MATCHES_PER_SEARCH,
    }
  );

  if (error) throw error;

  const matches = (data ?? []) as MatchRow[];

  return matches
    .filter(
      (match: MatchRow) =>
        Number(match.similarity) >= threshold
    )
    .map((match: MatchRow) => ({
      id: match.id,
      title: match.title,
      content: match.content,
      memory_date: match.memory_date,
      similarity: Number(match.similarity),
      matched_from: sourceType,
      matched_text: text,
    }));
}

export async function findPastConnections(
  userId: string,
  content: string,
  memoryDate: string
): Promise<Connection[]> {
  const candidates: Connection[] = [];

  // 1. Search the entire journal.
  const wholeMatches = await searchPastMemories(
    userId,
    content,
    memoryDate,
    WHOLE_JOURNAL_THRESHOLD,
    "whole_journal"
  );

  candidates.push(...wholeMatches);

  // 2. Search individual topics and sentence groups.
  const segments = createSearchSegments(content);

  for (const segment of segments) {
    const segmentMatches = await searchPastMemories(
      userId,
      segment,
      memoryDate,
      SEGMENT_THRESHOLD,
      "segment"
    );

    candidates.push(...segmentMatches);
  }

  // 3. Keep the strongest match for each past journal.
  const bestByMemory = new Map<string, Connection>();

  for (const candidate of candidates) {
    const existing = bestByMemory.get(candidate.id);

    if (
      !existing ||
      candidate.similarity > existing.similarity
    ) {
      bestByMemory.set(candidate.id, candidate);
    }
  }

  // 4. Rank strongest matches and return up to three.
  return Array.from(bestByMemory.values())
    .sort((a, b) => b.similarity - a.similarity)
    .slice(0, MAX_CONNECTIONS);
}