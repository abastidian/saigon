from typing import Iterable, Optional, Callable

__all__ = [
    'is_true_or_valid',
    'first',
    'contains',
    'select',
    'reduce',
    'convert',
    'apply'
]


def is_true_or_valid[ItemType](item: ItemType) -> bool:
    """
    Checks the input value is not none or if it's True

    Args:
        item: Input value to check against

    Returns:
        True if the input value is not None, or its
        actual value is `ItemType` is bool
    """
    return (
        item is not None
        and (
            item is True if isinstance(item, bool) else True
        )
    )


def first[ItemType](
        item_list: Iterable[ItemType],
        condition: Optional[Callable[[ItemType], bool]] = is_true_or_valid
) -> Optional[ItemType]:
    """
    Returns the first item in `item_list` that meets the specified `condition`.

    Args:
        item_list: Iterable of items of type `ItemType`
        condition (Optional): Condition logic to apply to an item. Default is set
        to `is_true_or_valid`

    Returns:
        First item that meets the condition
    """
    for item in item_list:
        if condition(item):
            return item

    return None


def contains[ItemType](
        item_list: Iterable[ItemType],
        condition: Callable[[ItemType], bool] = is_true_or_valid
) -> bool:
    """
    Checks whether `item_list` contains at least one element that meets the
    specified `condition`.

    Args:
        item_list: Iterable of items of type `ItemType`
        condition (Optional): Condition logic to apply to an item. Default is set
        to `is_true_or_valid`

    Returns:
        True if at least one item meets the condition
    """
    return first(item_list, condition) is not None


def select[ItemType](
        item_list: Iterable[ItemType],
        condition: Callable[[ItemType], bool] = is_true_or_valid
) -> Iterable[ItemType]:
    """
    Returns the subset of items that meets the specified `condition`.

    Args:
        item_list: Iterable of items of type `ItemType`
        condition (Optional): Condition logic to apply to an item. Default is set
        to `is_true_or_valid`

    Returns:
        An iterable with the selected items
    """
    return [
        item for item in item_list if condition(item)
    ]


def reduce[ItemType, ReduceType](
        item_list: Iterable[ItemType],
        reduce_function: Callable[[ItemType, Optional[ReduceType]], ReduceType]
) -> Optional[ReduceType]:
    result = None
    for item in item_list:
        result = reduce_function(item, result)

    return result


def convert[ItemType, MappedType](
        item_list: Iterable[ItemType],
        map_function: Callable[[ItemType], Optional[MappedType]]
):
    return [
        map_function(item) for item in item_list
    ]


def apply[ItemType](
        item_list: Iterable[ItemType],
        apply_function: Callable[[ItemType], None]
):
    for item in item_list:
        apply_function(item)
