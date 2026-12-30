// Executes the real schema, RLS policies, vector trigger, and search in PostgreSQL/WASM.
// PGMQ is tested separately against native PostgreSQL; it is not included in PGlite.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { PGlite } from "@electric-sql/pglite";
import { vector } from "@electric-sql/pglite-pgvector";

for (const vectorSchema of ["extensions", "public"]) {
  const db = new PGlite({ extensions: { vector } });
  const ownerA = "a".repeat(32),
    ownerB = "b".repeat(32);
  const migration = await readFile(
    new URL("../apps/api/migrations/001_core.sql", import.meta.url),
    "utf8",
  );
  async function asOwner(owner, fn) {
    return db.transaction(async (tx) => {
      await tx.exec(
        "SET LOCAL ROLE intelliarchive_api; SET LOCAL search_path=pg_catalog,intelliarchive,extensions,public;",
      );
      await tx.query("SELECT set_config('app.owner_id',$1,true)", [owner]);
      return fn(tx);
    });
  }
  async function denied(owner, sql, params = []) {
    await assert.rejects(
      asOwner(owner, (tx) => tx.query(sql, params)),
      /row-level security|foreign key|permission denied/i,
    );
  }
  try {
    if (vectorSchema === "public")
      await db.exec("CREATE EXTENSION vector WITH SCHEMA public");
    await db.transaction((tx) => tx.exec(migration));
    await db.transaction(async (tx) =>
      tx.exec(
        await readFile(
          new URL(
            "../apps/api/migrations/003_provider_keys.sql",
            import.meta.url,
          ),
          "utf8",
        ),
      ),
    );
    assert.equal(
      (
        await db.query(
          "SELECT n.nspname FROM pg_extension e JOIN pg_namespace n ON n.oid=e.extnamespace WHERE e.extname='vector'",
        )
      ).rows[0].nspname,
      vectorSchema,
      "Existing vector installation must not be moved",
    );
    for (const [owner, subject, doc, chunk, conversation, message, term] of [
      [ownerA, "sa", "da", "ca", "va", "ma", "mitochondria"],
      [ownerB, "sb", "db", "cb", "vb", "mb", "photosynthesis"],
    ]) {
      await asOwner(owner, async (tx) => {
        await tx.query("INSERT INTO workspaces VALUES ($1,$2,1)", [
          owner,
          owner,
        ]);
        await tx.query("INSERT INTO subjects VALUES ($1,$2,'General')", [
          subject,
          owner,
        ]);
        await tx.query(
          "INSERT INTO documents(id,owner,subject_id,name,file_type,content_hash,size,status,created_at) VALUES ($1,$2,$3,'notes.txt','txt','hash',10,'ready',1)",
          [doc, owner, subject],
        );
        await tx.query("INSERT INTO pages VALUES ($1,1,$2)", [doc, term]);
        const embedding = JSON.stringify([1, ...Array(767).fill(0)]);
        await tx.query(
          "INSERT INTO chunks(id,document_id,page,position,text,embedding) VALUES ($1,$2,1,0,$3,$4)",
          [chunk, doc, term, embedding],
        );
        await tx.query(
          "INSERT INTO conversations VALUES ($1,$2,$3,'question',1)",
          [conversation, owner, subject],
        );
        await tx.query(
          "INSERT INTO messages(id,conversation_id,role,content,created_at) VALUES ($1,$2,'user','hello',1)",
          [message, conversation],
        );
      });
    }
    await asOwner(ownerA, async (tx) => {
      for (const table of [
        "workspaces",
        "subjects",
        "documents",
        "pages",
        "chunks",
        "conversations",
        "messages",
      ]) {
        assert.equal(
          (await tx.query(`SELECT * FROM ${table}`)).rows.length,
          1,
          `${table} isolation`,
        );
      }
      assert.equal(
        (
          await tx.query(
            "UPDATE documents SET name='stolen' WHERE id='db' RETURNING id",
          )
        ).rows.length,
        0,
      );
      assert.equal(
        (await tx.query("DELETE FROM conversations WHERE id='vb' RETURNING id"))
          .rows.length,
        0,
      );
      assert.equal(
        (
          await tx.query(
            "SELECT id FROM chunks WHERE search_vector @@ websearch_to_tsquery('english','mitochondria')",
          )
        ).rows[0].id,
        "ca",
      );
      assert.equal(
        (
          await tx.query(
            "SELECT id FROM chunks WHERE search_vector @@ websearch_to_tsquery('english','photosynthesis')",
          )
        ).rows.length,
        0,
      );
      const nearest = await tx.query(
        "SELECT id,embedding_vector <=> $1::vector AS distance FROM chunks ORDER BY embedding_vector <=> $1::vector",
        [JSON.stringify([1, ...Array(767).fill(0)])],
      );
      assert.equal(nearest.rows[0].id, "ca");
      assert.equal(nearest.rows[0].distance, 0);
    });
    await denied(ownerA, "INSERT INTO subjects VALUES ('rogue',$1,'Stolen')", [
      ownerB,
    ]);
    await denied(
      ownerA,
      "INSERT INTO documents(id,owner,subject_id,name,file_type,content_hash,size,created_at) VALUES ('rogue',$1,'sb','x.txt','txt','x',1,1)",
      [ownerA],
    );
    await denied(ownerA, "INSERT INTO pages VALUES ('db',2,'stolen')");
    await denied(
      ownerA,
      "INSERT INTO chunks(id,document_id,page,position,text) VALUES ('rogue','db',2,0,'stolen')",
    );
    await denied(
      ownerA,
      "INSERT INTO messages(id,conversation_id,role,content,created_at) VALUES ('rogue','vb','user','stolen',1)",
    );
    for (const [owner, provider] of [
      [ownerA, "gemini"],
      [ownerA, "anthropic"],
      [ownerB, "openai"],
    ])
      await asOwner(owner, (tx) =>
        tx.query(
          "INSERT INTO provider_credentials VALUES ($1,$2,'encrypted-test-token','test-model','1234',1)",
          [owner, provider],
        ),
      );
    await asOwner(ownerA, async (tx) => {
      assert.equal(
        (await tx.query("SELECT * FROM provider_credentials")).rows.length,
        2,
      );
      assert.equal(
        (
          await tx.query(
            "DELETE FROM provider_credentials WHERE owner=$1 RETURNING provider",
            [ownerB],
          )
        ).rows.length,
        0,
      );
      for (let i = 0; i < 2; i++)
        assert.equal(
          (
            await tx.query(
              "INSERT INTO demo_usage VALUES ($1,'2026-11-17',1) ON CONFLICT(owner,day) DO UPDATE SET questions=demo_usage.questions+1 WHERE demo_usage.questions<2 RETURNING questions",
              [ownerA],
            )
          ).rows[0].questions,
          i + 1,
        );
      assert.equal(
        (
          await tx.query(
            "INSERT INTO demo_usage VALUES ($1,'2026-11-17',1) ON CONFLICT(owner,day) DO UPDATE SET questions=demo_usage.questions+1 WHERE demo_usage.questions<2 RETURNING questions",
            [ownerA],
          )
        ).rows.length,
        0,
      );
    });
    await denied(
      ownerA,
      "INSERT INTO provider_credentials VALUES ($1,'gemini','cipher','model','1234',1)",
      [ownerB],
    );
    await denied(ownerA, "INSERT INTO demo_usage VALUES ($1,'2026-11-17',1)", [
      ownerB,
    ]);
    await asOwner("", async (tx) => {
      for (const table of [
        "workspaces",
        "documents",
        "chunks",
        "messages",
        "provider_credentials",
        "demo_usage",
      ])
        assert.equal(
          (await tx.query(`SELECT * FROM ${table}`)).rows.length,
          0,
          "missing identity fails closed",
        );
    });
    await db.transaction(async (tx) => {
      await tx.exec(
        "SET LOCAL ROLE intelliarchive_worker; SET LOCAL search_path=pg_catalog,intelliarchive,extensions,public",
      );
      assert.equal((await tx.query("SELECT id FROM documents")).rows.length, 2);
      assert.deepEqual(
        (
          await tx.query(
            "SELECT provider FROM provider_credentials ORDER BY provider",
          )
        ).rows.map((row) => row.provider),
        ["gemini", "openai"],
      );
      await tx.query("UPDATE documents SET status='processing' WHERE id='da'");
    });
    await assert.rejects(
      db.transaction(async (tx) => {
        await tx.exec(
          "SET LOCAL ROLE intelliarchive_worker; SET LOCAL search_path=pg_catalog,intelliarchive,extensions,public",
        );
        await tx.query("SELECT * FROM messages");
      }),
      /permission denied/,
    );
    await assert.rejects(
      db.transaction(async (tx) => {
        await tx.exec(
          "SET LOCAL ROLE intelliarchive_worker; SET LOCAL search_path=pg_catalog,intelliarchive,extensions,public",
        );
        await tx.query("DELETE FROM provider_credentials");
      }),
      /permission denied/,
    );
    console.log(
      `PostgreSQL schema, two-account RLS, worker restrictions, native FTS and vector search passed (vector in ${vectorSchema}).`,
    );
  } finally {
    await db.close();
  }
}
