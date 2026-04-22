"""Production LLM-wired node implementations.

Step 4A wires three nodes to real LLM calls:

* ``market_analyst_node``       — app.services.agents.nodes.market_analyst_node
* ``trader_node``                — app.services.agents.nodes.trader_node
* ``portfolio_manager_node``     — app.services.agents.nodes.portfolio_manager_node

The other six nodes (fundamentals, news, sentiment, bull, bear, 3 risk personas)
ship with prompt specs but retain their Step-3 heuristic implementations until
Step 4B. Every heuristic is tagged ``# TODO-STEP4B: wire to real LLM``.
"""

from app.services.agents.nodes.analysts.fundamental_analyst_node import (
    make_fundamental_analyst_node,
)
from app.services.agents.nodes.analysts.market_analyst_node import (
    make_market_analyst_node,
)
from app.services.agents.nodes.analysts.news_analyst_node import (
    make_news_analyst_node,
)
from app.services.agents.nodes.analysts.sentiment_analyst_node import (
    make_sentiment_analyst_node,
)
from app.services.agents.nodes.portfolio_manager_node import make_portfolio_manager_node
from app.services.agents.nodes.researchers.bear_researcher_node import (
    make_bear_researcher_node,
)
from app.services.agents.nodes.researchers.bull_researcher_node import (
    make_bull_researcher_node,
)
from app.services.agents.nodes.risk.risk_manager_nodes import make_risk_manager_nodes
from app.services.agents.nodes.trader_node import make_trader_node

__all__ = [
    "make_bear_researcher_node",
    "make_bull_researcher_node",
    "make_fundamental_analyst_node",
    "make_market_analyst_node",
    "make_news_analyst_node",
    "make_portfolio_manager_node",
    "make_risk_manager_nodes",
    "make_sentiment_analyst_node",
    "make_trader_node",
]
