import tempfile
import json
from pathlib import Path
from typing import List, Callable, Generator

from pydantic import BaseModel

from ...model import QueryDataParams, QueryDataResult
from ...interface import EventHandler


__all__ = [
    'FetchResourceHandler'
]


class FetchResourceHandler[
    InputData, CustomQuerySelection, Result: Path | List[BaseModel]
](
    EventHandler[InputData, Result]
):
    def __init__(
            self,
            fetch_resource: Callable[[QueryDataParams[CustomQuerySelection]], QueryDataResult],
            build_query: Callable[[InputData], CustomQuerySelection],
            dump_to_file=True
    ):
        self._fetch_resource = fetch_resource
        self._build_query = build_query
        self._dump_to_file = dump_to_file

    def on_event(self, input_data: InputData) -> Generator[Result]:
        query_params = QueryDataParams(
            query=self._build_query(input_data)
        )
        result_elements = []
        while True:
            result = self._fetch_resource(query_params)
            result_elements.extend(result.data)
            if result.pagination_token:
                query_params = QueryDataParams(query=result.pagination_token)
            else:
                break

        if not self._dump_to_file:
            yield result_elements
            return

        output_file = tempfile.NamedTemporaryFile(
            mode='w', delete=False, encoding='utf-8', suffix='.json'
        )
        with output_file:
            json.dump(
                [
                    item.model_dump() if isinstance(item, BaseModel) else item
                    for item in result_elements
                ],
                output_file,
            )
        yield Path(output_file.name)
