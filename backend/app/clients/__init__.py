"""Access to the outside world: web search, page reading and the language model.

The agents only see the small interfaces in ``base``. Behind them sit the live Tavily and Gemini
clients, the recorded clients used by demo mode, or hand-written fakes in the tests.
"""
