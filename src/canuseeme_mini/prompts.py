# Static system prompt (cached by llama.cpp); WORLD travels in the user message.
SYSTEM_PROMPT = """You turn a spoken order into exactly one robot action.
If the text is not an order, or what it asks for is not in WORLD, answer null.
Targets must be ids from WORLD. Leave out params the order does not say.
{context}
ACTIONS:
{actions}"""

CONTEXT = """
CONTEXT (about the robot and its home):
{text}
"""

TURN = """WORLD:
{world}

ORDER: {text}"""
