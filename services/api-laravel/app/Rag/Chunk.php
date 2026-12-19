<?php

declare(strict_types=1);

namespace App\Rag;

final readonly class Chunk
{
    /**
     * @param  list<string>  $articleNumbers
     * @param  list<float>  $embedding
     */
    public function __construct(
        public string $id,
        public string $documentId,
        public int $pageNumber,
        public string $clearanceLevel,
        public string $content,
        public string $sectionHint = '',
        public array $articleNumbers = [],
        public array $embedding = [],
    ) {
    }
}
