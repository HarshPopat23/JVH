import json

import pytest

from jvh import Options, build_document


@pytest.fixture
def make(tmp_path):
    def create(schema, **kwargs):
        source = tmp_path / "my schema.json"
        source.write_text(json.dumps(schema), encoding="utf-8")
        return build_document(source, options=Options(**kwargs))

    return create
