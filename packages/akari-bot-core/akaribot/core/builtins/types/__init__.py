"""消息元素类型定义模块。"""

from akaribot.core.builtins.message.elements import (
    PlainElement,
    MarkdownElement,
    URLElement,
    FormattedTimeElement,
    I18NContextElement,
    ImageElement,
    AudioElement,
    VideoElement,
    EmbedFieldElement,
    EmbedElement,
    MentionElement,
    CardElement,
    ActionTextElement,
    ButtonElement,
    ButtonFrameElement,
    RawElement,
)

from typing import Union

MultimediaElement = Union[PlainElement, MarkdownElement, ImageElement, AudioElement, VideoElement, RawElement]

MessageElement = Union[
    MultimediaElement,
    URLElement,
    FormattedTimeElement,
    I18NContextElement,
    EmbedFieldElement,
    EmbedElement,
    MentionElement,
    CardElement,
    ActionTextElement,
    ButtonElement,
    ButtonFrameElement,
    None,
]

__all__ = ["MessageElement", "MultimediaElement"]
