"""What the game's data types say a chain of data functions gives, from `promotes.json`."""
from product.disk import datatypes


def test_the_data_types_say_what_a_name_is_of_and_the_name_of_the_call_does_not() -> None:
    assert datatypes.kind_of('HoldingView.GetCountyTitle.GetNameNoTooltip') == 'Title'
    assert datatypes.kind_of('ProvinceIcon.GetTitle.GetNameNoTierNoTooltip') == 'Title'
    assert datatypes.kind_of('Title.GetName') == 'Title'
    # The call says province and gives a title; the call says location and gives a province.
    assert datatypes.kind_of('HolyOrderCoAIcon.GetLeasedProvince.GetNameNoTierNoTooltip') == 'Title'
    assert datatypes.kind_of('SAIActivityLocationInfo.GetLocation.GetNameNoTooltip') == 'Province'
    assert datatypes.kind_of('HoldingView.GetCountyTitle.GetHolder') is None       # no name call
    assert datatypes.kind_of('HoldingView.GetNoSuchCall.GetName') is None


def test_a_key_is_followed_into_its_sentence_and_the_sentences_it_names() -> None:
    words = {'HEADER': 'The $INNER$ of all', 'INNER': '[TitleViewWindow.GetTitle.GetName]', 'PLAIN': 'Save'}
    assert datatypes.chains('HEADER', words) == ['TitleViewWindow.GetTitle.GetName']
    assert datatypes.chains('[Title.GetName|U] and [Province.GetName]', words) == ['Title.GetName', 'Province.GetName']
    assert datatypes.chains('PLAIN', words) == []
    assert datatypes.chains(None, words) == []
