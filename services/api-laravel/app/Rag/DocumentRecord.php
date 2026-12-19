<?php

declare(strict_types=1);

namespace App\Rag;

final readonly class DocumentRecord
{
    public function __construct(
        public string $id,
        public string $title,
        public string $category,
        public string $clearanceLevel,
        public string $versionStatus = 'active',
        public ?string $supersededByDocumentId = null,
    ) {
    }
}
