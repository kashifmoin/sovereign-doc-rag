<?php

declare(strict_types=1);

namespace App\Rag;

use App\Security\ClearancePolicy;
use App\Support\ArabicNormalizer;
use InvalidArgumentException;

final class HybridRetriever
{
    public function __construct(
        private readonly float $semanticWeight = 0.72,
        private readonly float $lexicalWeight = 0.28,
    ) {
        if ($semanticWeight < 0.0 || $lexicalWeight < 0.0 || ($semanticWeight + $lexicalWeight) <= 0.0) {
            throw new InvalidArgumentException('Retrieval weights must be non-negative and sum above zero.');
        }
    }

    /**
     * Generate parameterized PostgreSQL + pgvector HNSW query with RBAC pre-filtering.
     * Pre-filtering clearance_level prevents unauthorized chunks from ever entering ranking.
     *
     * @param  list<string>  $allowedClearances
     * @return array{sql: string, bindings: array<string, mixed>}
     */
    public function buildPgVectorSql(array $allowedClearances, int $limit = 8, ?string $category = null): array
    {
        if ($allowedClearances === []) {
            throw new InvalidArgumentException('At least one clearance tier must be specified.');
        }
        foreach ($allowedClearances as $level) {
            ClearancePolicy::assertValidClearance($level);
        }

        $safeLimit = max(1, min(50, $limit));
        $placeholders = [];
        $bindings = ['limit' => $safeLimit];
        foreach (array_values($allowedClearances) as $idx => $level) {
            $name = "clr_{$idx}";
            $placeholders[] = ":{$name}";
            $bindings[$name] = $level;
        }

        $categoryClause = '';
        if ($category !== null && trim($category) !== '') {
            $categoryClause = ' AND d.category = :category';
            $bindings['category'] = trim($category);
        }

        $inList = implode(', ', $placeholders);
        $sql = <<<SQL
            SELECT
                c.id,
                c.document_id,
                c.page_number,
                c.section_hint,
                c.article_numbers,
                c.content,
                d.title,
                d.version_status,
                d.clearance_level,
                1 - (c.embedding <=> :query_embedding::vector) AS semantic_score,
                ts_rank_cd(c.search_tsv, plainto_tsquery('simple', :query_text)) AS lexical_score
            FROM document_chunks c
            INNER JOIN documents d ON d.id = c.document_id
            WHERE d.index_status = 'ready'
              AND c.clearance_level IN ({$inList})
              AND d.clearance_level IN ({$inList}){$categoryClause}
            ORDER BY c.embedding <=> :query_embedding::vector ASC
            LIMIT :limit
            SQL;

        return ['sql' => trim($sql), 'bindings' => $bindings];
    }

    /**
     * In-memory hybrid ranking matching the production scoring formula.
     * Guarantees clearance isolation and balanced active/superseded coverage for diff queries.
     *
     * @param  list<Chunk>  $chunks
     * @param  array<string, DocumentRecord>  $documentsById
     * @param  list<float>  $queryVector
     * @return list<array{chunk: Chunk, document: DocumentRecord, score: float, semantic: float, lexical: float}>
     */
    public function rank(
        string $question,
        array $chunks,
        array $documentsById,
        array $queryVector,
        string $userMaxClearance,
        int $limit = 8,
        ?string $category = null,
    ): array {
        $allowedSet = array_flip(ClearancePolicy::allowedLevelsFor($userMaxClearance));
        $terms = ArabicNormalizer::extractSearchTerms($question);
        $articleNumbers = ArabicNormalizer::extractArticleNumbers($question);
        $hasVector = $queryVector !== [];
        $categoryFilter = $category !== null ? trim($category) : '';

        $scored = [];
        foreach ($chunks as $chunk) {
            if (! isset($allowedSet[$chunk->clearanceLevel])) {
                continue;
            }
            $doc = $documentsById[$chunk->documentId] ?? null;
            if ($doc === null || ! isset($allowedSet[$doc->clearanceLevel])) {
                continue;
            }
            if ($categoryFilter !== '' && $doc->category !== $categoryFilter) {
                continue;
            }

            $semantic = ($hasVector && $chunk->embedding !== [])
                ? max(0.0, $this->cosineSimilarity($queryVector, $chunk->embedding))
                : 0.0;

            $lexical = $this->lexicalScore($chunk, $doc, $terms, $articleNumbers);

            $score = $hasVector
                ? ($this->semanticWeight * $semantic) + ($this->lexicalWeight * $lexical)
                : $lexical;

            if ($score > 0.0) {
                $scored[] = [
                    'chunk' => $chunk,
                    'document' => $doc,
                    'score' => round($score, 4),
                    'semantic' => round($semantic, 4),
                    'lexical' => round($lexical, 4),
                ];
            }
        }

        usort($scored, static fn (array $a, array $b): int => $b['score'] <=> $a['score']);

        return $this->balanceVersionCoverage($scored, max(1, $limit));
    }

    /**
     * @param  list<float>  $a
     * @param  list<float>  $b
     */
    public function cosineSimilarity(array $a, array $b): float
    {
        $n = min(count($a), count($b));
        if ($n === 0) {
            return 0.0;
        }

        $dot = 0.0;
        $normA = 0.0;
        $normB = 0.0;
        for ($i = 0; $i < $n; $i++) {
            $va = $a[$i];
            $vb = $b[$i];
            $dot += $va * $vb;
            $normA += $va * $va;
            $normB += $vb * $vb;
        }

        if ($normA <= 0.0 || $normB <= 0.0) {
            return 0.0;
        }

        return $dot / (sqrt($normA) * sqrt($normB));
    }

    /**
     * @param  list<string>  $terms
     * @param  list<string>  $articleNumbers
     */
    private function lexicalScore(Chunk $chunk, DocumentRecord $doc, array $terms, array $articleNumbers): float
    {
        $haystack = ArabicNormalizer::foldForSearch($chunk->content . ' ' . $chunk->sectionHint . ' ' . $doc->title);
        $termHits = 0;
        foreach ($terms as $term) {
            if (mb_strpos($haystack, $term, 0, 'UTF-8') !== false) {
                $termHits++;
            }
        }
        $termRatio = $terms === [] ? 0.0 : ($termHits / count($terms));

        $articleBonus = 0.0;
        if ($articleNumbers !== []) {
            $chunkArticles = array_flip($chunk->articleNumbers);
            foreach ($articleNumbers as $num) {
                if (isset($chunkArticles[$num]) || str_contains($haystack, "article {$num}") || str_contains($haystack, "الماده {$num}")) {
                    $articleBonus = 0.35;
                    break;
                }
            }
        }

        return min(1.0, (0.75 * $termRatio) + $articleBonus);
    }

    /**
     * Ensure both active/amendment and superseded versions appear when both match a comparison query.
     *
     * @param  list<array{chunk: Chunk, document: DocumentRecord, score: float, semantic: float, lexical: float}>  $scored
     * @return list<array{chunk: Chunk, document: DocumentRecord, score: float, semantic: float, lexical: float}>
     */
    private function balanceVersionCoverage(array $scored, int $limit): array
    {
        $superseded = array_values(array_filter(
            $scored,
            static fn (array $row): bool => $row['document']->versionStatus === 'superseded',
        ));
        $current = array_values(array_filter(
            $scored,
            static fn (array $row): bool => in_array($row['document']->versionStatus, ['active', 'amendment'], true),
        ));

        if ($superseded === [] || $current === []) {
            return array_slice($scored, 0, $limit);
        }

        $selected = [];
        $seen = [];
        $half = max(1, intdiv($limit, 2));

        foreach (array_slice($current, 0, $half) as $row) {
            $selected[] = $row;
            $seen[$row['chunk']->id] = true;
        }
        foreach (array_slice($superseded, 0, $half) as $row) {
            if (! isset($seen[$row['chunk']->id])) {
                $selected[] = $row;
                $seen[$row['chunk']->id] = true;
            }
        }
        foreach ($scored as $row) {
            if (count($selected) >= $limit) {
                break;
            }
            if (! isset($seen[$row['chunk']->id])) {
                $selected[] = $row;
                $seen[$row['chunk']->id] = true;
            }
        }

        usort($selected, static fn (array $a, array $b): int => $b['score'] <=> $a['score']);

        return array_slice($selected, 0, $limit);
    }
}
