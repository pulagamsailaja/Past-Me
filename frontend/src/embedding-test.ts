
import { pipeline } from "@huggingface/transformers";
import { supabase } from "./lib/supabase";

const sentences = [
  "Moving to a new country was difficult, but I learned to become independent.",
  "I was nervous about my first day at university, but I made new friends.",
  "I miss my family and sometimes wonder whether moving away was worth it.",
  "Today I completed my assignments, went to work, and felt productive.",
  "I had a difficult conversation with my friend and felt disappointed afterward.",
];

const status = document.getElementById("status")!;
const result = document.getElementById("result")!;

async function testMultipleRetrievals() {
  try {
    status.textContent = "Verifying your account...";

    const { data: authData, error: authError } =
      await supabase.auth.getUser();

    if (authError || !authData.user) {
      throw new Error("Please sign in to Past Me first.");
    }

    const userId = authData.user.id;

    status.textContent = "Loading FP32 embedding model...";

    const extractor = await pipeline(
      "feature-extraction",
      "Xenova/all-MiniLM-L6-v2",
      { dtype: "fp32" }
    );

    const results = [];

    for (let i = 0; i < sentences.length; i++) {
      status.textContent =
        `Testing retrieval ${i + 1} of ${sentences.length}...`;

      const output = await extractor(sentences[i], {
        pooling: "mean",
        normalize: true,
      });

      const browserVector = Array.from(
        output.data as Float32Array
      );

      const response = await fetch(
        `/python-reference-${i + 1}.json`
      );

      if (!response.ok) {
        throw new Error(
          `Python reference ${i + 1} not found.`
        );
      }

      const pythonVector: number[] = await response.json();

      const beforeDate = new Date().toISOString();

      const [pythonResult, browserResult] = await Promise.all([
        supabase.rpc("match_memories", {
          query_embedding: `[${pythonVector.join(",")}]`,
          match_user_id: userId,
          before_date: beforeDate,
          match_count: 10,
        }),
        supabase.rpc("match_memories", {
          query_embedding: `[${browserVector.join(",")}]`,
          match_user_id: userId,
          before_date: beforeDate,
          match_count: 10,
        }),
      ]);

      if (pythonResult.error) {
        throw new Error(
          `Python retrieval ${i + 1}: ${pythonResult.error.message}`
        );
      }

      if (browserResult.error) {
        throw new Error(
          `Browser retrieval ${i + 1}: ${browserResult.error.message}`
        );
      }
      
        type RetrievalRow = {
        id: string;
        similarity: number | string;
      };

      const pythonRows = (
        (pythonResult.data ?? []) as RetrievalRow[]
      ).map((row: RetrievalRow) => ({
        id: row.id,
        similarity: Number(row.similarity),
      }));

      const browserRows = (
        (browserResult.data ?? []) as RetrievalRow[]
      ).map((row: RetrievalRow) => ({
        id: row.id,
        similarity: Number(row.similarity),
      }));

      const pythonIds = pythonRows.map(
        (row: RetrievalRow) => row.id
      );

      const browserIds = browserRows.map(
        (row: RetrievalRow) => row.id
      );
    
      results.push({
        test: i + 1,
        pythonResultCount: pythonRows.length,
        browserResultCount: browserRows.length,
        sameRanking:
          JSON.stringify(pythonIds) === JSON.stringify(browserIds),
        pythonRanking: pythonRows,
        browserRanking: browserRows,
      });
    }

    result.textContent = JSON.stringify(
      {
        accountVerified: true,
        precision: "fp32",
        totalQueries: results.length,
        allRankingsMatch: results.every(
          (item) => item.sameRanking
        ),
        comparisons: results,
      },
      null,
      2
    );

    status.textContent = "All five retrieval tests completed!";
  } catch (error) {
    status.textContent = "Retrieval comparison failed.";
    result.textContent = String(error);
    console.error(error);
  }
}

testMultipleRetrievals();
