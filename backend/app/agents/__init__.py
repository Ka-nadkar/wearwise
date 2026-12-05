"""The agents: one small module per question the user wants answered.

* ``resolver``: what product is behind this link?
* ``prices``: which other shops sell the same product, and for how much?
* ``reviews``: what do people who bought it say?
* ``specs``: what is it made of, and how is it cared for?

Each agent asks Tavily and Gemini for proposals and keeps only what plain code can verify.
The ``orchestrator`` runs the last three in parallel once the resolver has identified the product.
"""
