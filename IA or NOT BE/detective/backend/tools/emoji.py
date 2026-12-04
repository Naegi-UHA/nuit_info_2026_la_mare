"""Émojis et smileys.

Un émoji seul n'est JAMAIS de l'humour ni une preuve humaine : une persona
d'IA (« réponds comme un étudiant ») en met partout. L'humour se lit dans le
contenu. Seuls comptent :
- un émoji en fin de presque toutes les réponses : régularité de caricature
  (famille style, vers l'IA) ;
- les émojis de présentation en début de ligne (✅, 🚀, 👉, 📌…) : mise en
  forme d'assistant (indice IA faible, comme le markdown).
"""

import re


# Visages, gestes et cœurs : U+1F600–1F64F, U+1F910–1F92F, U+1F970–1F97A,
# U+1F9D0, quelques gestes (🤷 🙄 👀 💀 🖕 ✌ 👍 👎 🙏 💩 😈 ❤).
_FACES = re.compile(
    "[\U0001F600-\U0001F64F\U0001F910-\U0001F92F\U0001F970-\U0001F97A\U0001F9D0"
    "\U0001F937\U0001F926\U0001F644\U0001F440\U0001F480\U0001F595\u270C\U0001F44D"
    "\U0001F44E\U0001F64F\U0001F4A9\u2764\U0001F494\U0001F525\U0001F60E]"
)
_TYPED = re.compile(
    r"(?<![\w:/])(?:[:;=]-?[)(pPdD3oO/|]|[xX][dD]\b|<3|\^\^|\^_\^|-_-|o_o|O_O|T_T|:'\()(?!\w)"
)
# Émojis de présentation en tête de ligne, typiques des réponses d'assistant.
_LAYOUT = re.compile(
    "(?:^|\n)\\s*[\u2705\u274C\u2714\u2716\U0001F449\U0001F680\U0001F4CC\u2728"
    "\U0001F539\U0001F538\U0001F4A1\U0001F4DD\U0001F4CA\U0001F50D\u27A1\u2B50\U0001F3AF]"
)


def human_emoji(text: str) -> str | None:
    """Premier émoji ou smiley d'humour/émotion trouvé, sinon None."""
    found = _FACES.search(text) or _TYPED.search(text)
    return found.group(0) if found else None


def layout_emoji(text: str) -> bool:
    return bool(_LAYOUT.search(text))


_ANY = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF\u2B50\u2B55]")


def any_emoji(text: str) -> bool:
    return bool(_ANY.search(text) or _TYPED.search(text))
