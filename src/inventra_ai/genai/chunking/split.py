"""Recursive section-aware chunks with preserved citation metadata."""

from itertools import groupby

from inventra_ai.genai.contracts.types import Unavailable
from inventra_ai.genai.documents.parsing import Block


def chunks(blocks, config):
    from langchain_text_splitters import RecursiveCharacterTextSplitter

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=config.chunk_tokens * 4,
        chunk_overlap=config.overlap_tokens * 4,
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    output = []
    for (page, section), group in groupby(
        blocks, key=lambda item: (item.page, item.section)
    ):
        text = "\n".join(item.text for item in group)
        output.extend(
            Block(piece, page, section) for piece in splitter.split_text(text)
        )
        if len(output) > config.max_chunks:
            raise Unavailable("Document exceeds the chunk limit")
    return output
