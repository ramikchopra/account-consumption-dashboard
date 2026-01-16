"""
AI Analyst for Account Consumption Dashboard
Answers natural language questions about the data
"""

import os
import logging
import json
from typing import Dict, Any, List, Optional
from datetime import datetime

logger = logging.getLogger(__name__)

# Correct account name mappings
ACCOUNT_MAPPINGS = {
    "capital one": "Capital One Financial",
    "capital one bank": "Capital One Financial",
    "cap1": "Capital One Financial",
    "citi": "Citigroup",
    "citigroup": "Citigroup",
    "citibank": "Citigroup",
    "bank of america": "Bank of America",
    "bofa": "Bank of America",
    "boa": "Bank of America",
    "wells fargo": "Wells Fargo",
    "wells": "Wells Fargo",
}

# Product/SKU keywords for query building
PRODUCT_KEYWORDS = {
    "serverless sql": ["serverless", "sql_serverless", "SERVERLESS"],
    "sql warehouse": ["sql_warehouse", "SQL_WAREHOUSE", "classic_sql"],
    "delta lake": ["delta", "DELTA_LAKE"],
    "unity catalog": ["unity", "UC_", "catalog"],
    "ml runtime": ["ml_runtime", "ML_RUNTIME", "mlruntime"],
    "model serving": ["model_serving", "MODEL_SERVING", "serving"],
    "workflows": ["workflows", "jobs", "JOBS"],
    "photon": ["photon", "PHOTON"],
    "streaming": ["streaming", "STREAMING"],
}


class AIAnalyst:
    """
    AI-powered analyst for answering questions about account data.
    
    Uses OpenAI GPT-4 for natural language understanding and
    intelligent insights generation. Falls back to smart mock
    responses with live Databricks queries when API key not available.
    """
    
    def __init__(self, databricks_client=None):
        self.api_key = os.getenv("OPENAI_API_KEY", "")
        self.model = os.getenv("AI_MODEL", "gpt-4")
        self.mock_mode = not bool(self.api_key) or os.getenv("AI_MOCK_MODE", "false").lower() == "true"
        self.databricks_client = databricks_client
        
        if self.mock_mode:
            logger.info("AI Analyst running in mock mode (with live Databricks queries)")
    
    async def answer_question(self, question: str, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Answer a natural language question about the data.
        
        Args:
            question: The user's question
            context: Current data context (accounts, DBU, products, etc.)
            
        Returns:
            Response with answer and relevant data sources
        """
        if self.mock_mode:
            return self._generate_mock_answer(question, context)
        
        try:
            import openai
            
            client = openai.OpenAI(api_key=self.api_key)
            
            system_prompt = self._build_system_prompt(context)
            
            response = client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": question}
                ],
                temperature=0.7,
                max_tokens=1000
            )
            
            answer = response.choices[0].message.content
            
            return {
                "question": question,
                "answer": answer,
                "data_sources": self._identify_data_sources(question),
                "charts": self._suggest_charts(question, context)
            }
            
        except Exception as e:
            logger.error(f"AI Analyst error: {e}")
            return self._generate_mock_answer(question, context)
    
    def _build_system_prompt(self, context: Dict[str, Any]) -> str:
        """Build the system prompt with current data context."""
        return f"""You are an AI analyst for a sales team at Databricks. You help analyze account consumption data, pipeline metrics, and product usage.

CURRENT DATA CONTEXT:
{json.dumps(context, indent=2, default=str)}

KEY ACCOUNTS YOU'RE TRACKING:
- Capital One Bank
- Citi
- Bank of America
- Wells Fargo

METRICS YOU CAN ANALYZE:
1. DBU (Databricks Units) consumption - week over week and month over month
2. Product usage by product (Delta Lake, Unity Catalog, ML Runtime, SQL Warehouse, Workflows, Model Serving)
3. Use cases driving consumption (Data Engineering, ML/AI, BI & Analytics, Streaming, Data Science, ETL)
4. Pipeline value and opportunities
5. Target/quota attainment

RESPONSE GUIDELINES:
- Be specific with numbers and percentages
- Highlight trends and anomalies
- Provide actionable insights
- If asked about forecasts, be clear about assumptions
- Format large numbers with commas for readability
- Use bullet points for lists"""

    def _identify_data_sources(self, question: str) -> List[str]:
        """Identify which data sources are relevant to the question."""
        sources = []
        
        question_lower = question.lower()
        
        if any(word in question_lower for word in ["dbu", "consumption", "usage"]):
            sources.append("GTMHub Consumption API")
        
        if any(word in question_lower for word in ["pipeline", "opportunity", "deal"]):
            sources.append("Salesforce Pipeline Data")
        
        if any(word in question_lower for word in ["product", "delta", "unity", "ml runtime", "sql", "workflow"]):
            sources.append("GTMHub Product Usage")
        
        if any(word in question_lower for word in ["target", "quota", "goal", "tracking"]):
            sources.append("GTMHub Target Progress")
        
        if any(word in question_lower for word in ["account", "capital one", "citi", "bofa", "wells fargo", "bank"]):
            sources.append("Account Metrics")
        
        if not sources:
            sources.append("All available data sources")
        
        return sources
    
    def _suggest_charts(self, question: str, context: Dict[str, Any]) -> Optional[List[Dict]]:
        """Suggest relevant charts based on the question."""
        question_lower = question.lower()
        charts = []
        
        if "week over week" in question_lower or "wow" in question_lower:
            charts.append({
                "type": "bar",
                "title": "Week over Week DBU Change by Use Case",
                "data_key": "dbu_by_usecase"
            })
        
        if "product" in question_lower and ("increase" in question_lower or "decrease" in question_lower):
            charts.append({
                "type": "bar",
                "title": "Monthly Product Usage Change",
                "data_key": "product_usage"
            })
        
        if "pipeline" in question_lower or "account" in question_lower:
            charts.append({
                "type": "pie",
                "title": "Pipeline by Account",
                "data_key": "pipeline"
            })
        
        if "target" in question_lower or "quota" in question_lower:
            charts.append({
                "type": "gauge",
                "title": "Target Attainment",
                "data_key": "target_progress"
            })
        
        return charts if charts else None
    
    def _generate_mock_answer(self, question: str, context: Dict[str, Any]) -> Dict[str, Any]:
        """Generate a mock answer based on the question and context."""
        question_lower = question.lower()
        
        # Extract relevant data from context
        accounts = context.get("accounts", [])
        dbu_data = context.get("dbu_by_usecase", [])
        product_data = context.get("product_usage", [])
        pipeline = context.get("pipeline", [])
        target = context.get("target_progress", {})
        
        answer = ""
        needs_async = False
        
        # Check if this is a product/SKU specific question that needs Databricks query
        product_question_keywords = ["serverless", "sql", "warehouse", "delta", "unity", "ml runtime", 
                                      "model serving", "workflows", "photon", "streaming", "sku", "product"]
        account_mentioned = any(acc in question_lower for acc in ACCOUNT_MAPPINGS.keys())
        product_mentioned = any(kw in question_lower for kw in product_question_keywords)
        
        if account_mentioned and product_mentioned:
            # This needs async Databricks query - flag it
            needs_async = True
            answer = "NEEDS_ASYNC_QUERY"
        
        # Week over week DBU by use case
        elif "week over week" in question_lower or "wow" in question_lower:
            answer = self._answer_wow_dbu(dbu_data)
        
        # Product usage trends
        elif "product" in question_lower and ("increase" in question_lower or "decrease" in question_lower or "monthly" in question_lower):
            answer = self._answer_product_usage(product_data)
        
        # Pipeline / accounts in pipeline
        elif "pipeline" in question_lower or "generating" in question_lower:
            answer = self._answer_pipeline(pipeline)
        
        # Target tracking
        elif "target" in question_lower or "quota" in question_lower or "tracking" in question_lower or "goal" in question_lower:
            answer = self._answer_target(target)
        
        # Account-specific questions (general)
        elif account_mentioned:
            answer = self._answer_account_specific(question_lower, accounts)
        
        # Generic question
        else:
            answer = self._answer_general(question, context)
        
        return {
            "question": question,
            "answer": answer,
            "data_sources": self._identify_data_sources(question),
            "charts": self._suggest_charts(question, context),
            "needs_async": needs_async
        }
    
    def _answer_wow_dbu(self, dbu_data: List[Dict]) -> str:
        """Answer about week-over-week DBU changes."""
        if not dbu_data:
            return "I don't have week-over-week DBU data available at the moment."
        
        # Find biggest increases and decreases
        sorted_data = sorted(dbu_data, key=lambda x: x.get("wow_change_percent", 0), reverse=True)
        
        increasing = [d for d in sorted_data if d.get("wow_change_percent", 0) > 0]
        decreasing = [d for d in sorted_data if d.get("wow_change_percent", 0) < 0]
        
        answer = "📊 **Week over Week DBU Changes by Use Case:**\n\n"
        
        if increasing:
            answer += "**🔼 Increasing:**\n"
            for d in increasing[:3]:
                answer += f"- **{d['use_case']}**: +{d['wow_change_percent']:.1f}% ({d['current_week_dbu']:,} DBUs this week vs {d['previous_week_dbu']:,} last week)\n"
        
        if decreasing:
            answer += "\n**🔽 Decreasing:**\n"
            for d in decreasing[:3]:
                answer += f"- **{d['use_case']}**: {d['wow_change_percent']:.1f}% ({d['current_week_dbu']:,} DBUs this week vs {d['previous_week_dbu']:,} last week)\n"
        
        # Add insight
        if increasing:
            top = increasing[0]
            answer += f"\n💡 **Key Insight:** {top['use_case']} shows the strongest growth at +{top['wow_change_percent']:.1f}%. Consider focusing expansion efforts here."
        
        return answer
    
    def _answer_product_usage(self, product_data: List[Dict]) -> str:
        """Answer about product usage changes."""
        if not product_data:
            return "I don't have product usage data available at the moment."
        
        increasing = [p for p in product_data if p.get("trend") == "up"]
        decreasing = [p for p in product_data if p.get("trend") == "down"]
        
        answer = "📈 **Monthly Product Usage Analysis:**\n\n"
        
        if increasing:
            answer += "**Products with Increased Usage:**\n"
            for p in sorted(increasing, key=lambda x: x.get("mom_change_percent", 0), reverse=True):
                answer += f"- **{p['product']}**: +{p['mom_change_percent']:.1f}% ({p['current_month']:,} → {p['previous_month']:,} DBUs)\n"
        
        if decreasing:
            answer += "\n**Products with Decreased Usage:**\n"
            for p in sorted(decreasing, key=lambda x: x.get("mom_change_percent", 0)):
                answer += f"- **{p['product']}**: {p['mom_change_percent']:.1f}% ({p['current_month']:,} → {p['previous_month']:,} DBUs)\n"
        
        # Add insight
        if increasing:
            top = max(increasing, key=lambda x: x.get("mom_change_percent", 0))
            answer += f"\n💡 **Key Insight:** {top['product']} is your fastest-growing product at +{top['mom_change_percent']:.1f}% MoM. This represents a great upsell opportunity."
        
        return answer
    
    def _answer_pipeline(self, pipeline: List[Dict]) -> str:
        """Answer about pipeline and account use cases."""
        if not pipeline:
            return "I don't have pipeline data available at the moment."
        
        # Sort by use cases count
        sorted_pipeline = sorted(pipeline, key=lambda x: x.get("use_cases_count", 0), reverse=True)
        total_pipeline = sum(p.get("pipeline_value", 0) for p in pipeline)
        total_use_cases = sum(p.get("use_cases_count", 0) for p in pipeline)
        
        answer = "🏦 **Accounts Generating Use Cases in Pipeline:**\n\n"
        
        for p in sorted_pipeline:
            pct = (p["pipeline_value"] / total_pipeline * 100) if total_pipeline > 0 else 0
            answer += f"- **{p['account_name']}**: {p['use_cases_count']} use cases | ${p['pipeline_value']:,} ({pct:.0f}% of pipeline) | Stage: {p['stage']}\n"
        
        answer += f"\n📊 **Totals:** {total_use_cases} use cases | ${total_pipeline:,} in pipeline\n"
        
        # Add insight
        top = sorted_pipeline[0]
        answer += f"\n💡 **Key Insight:** {top['account_name']} leads with {top['use_cases_count']} use cases. They're in {top['stage']} stage - prioritize closing activities."
        
        return answer
    
    def _answer_target(self, target: Dict) -> str:
        """Answer about target tracking."""
        if not target:
            return "I don't have target progress data available at the moment."
        
        percent = target.get("percent_complete", 0)
        gap = target.get("gap", 0)
        on_track = target.get("on_track", False)
        
        status_emoji = "✅" if on_track else "⚠️"
        status_text = "on track" if on_track else "behind target"
        
        answer = f"🎯 **Target Progress:**\n\n"
        answer += f"- **Current:** ${target.get('current', 0):,}\n"
        answer += f"- **Target:** ${target.get('target', 0):,}\n"
        answer += f"- **Attainment:** {percent:.1f}%\n"
        answer += f"- **Gap:** ${gap:,}\n"
        answer += f"- **Status:** {status_emoji} You're {status_text}\n"
        
        # Progress bar
        filled = int(percent / 5)
        bar = "█" * filled + "░" * (20 - filled)
        answer += f"\n[{bar}] {percent:.0f}%\n"
        
        # Add insight
        if on_track:
            answer += f"\n💡 **Key Insight:** Great progress! At ${target.get('current', 0):,}, you're {percent:.0f}% to your ${target.get('target', 0):,} target. Focus on closing the ${gap:,} gap."
        else:
            answer += f"\n⚠️ **Action Required:** You need ${gap:,} more to hit target. Consider accelerating deals in Negotiation stage."
        
        return answer
    
    def _answer_account_specific(self, question: str, accounts: List[Dict]) -> str:
        """Answer about a specific account."""
        # Find the account using flexible name matching
        account_name = None
        for search_term, canonical_name in ACCOUNT_MAPPINGS.items():
            if search_term in question:
                account_name = canonical_name
                break
        
        if not account_name:
            return "I couldn't find that account. Available accounts: Capital One Financial, Citigroup, Bank of America, Wells Fargo."
        
        # Find the account in our data
        account = next((a for a in accounts if account_name in a.get("account_name", "")), None)
        
        dbu = account.get("dbu_consumption", {}) if account else {}
        
        answer = f"🏦 **{account_name} Overview:**\n\n"
        
        if account:
            answer += f"**DBU Consumption:**\n"
            answer += f"- Current: ${dbu.get('current', 0):,.0f}\n"
            answer += f"- Previous: ${dbu.get('previous', 0):,.0f}\n"
            answer += f"- Change: {dbu.get('change_percent', 0):+.1f}% ({dbu.get('trend', 'stable')})\n\n"
            answer += f"**Pipeline:** ${account.get('pipeline_value', 0):,}\n"
            answer += f"**Active Use Cases:** {account.get('active_use_cases', 0)}\n\n"
            
            products = account.get("products", [])
            if products:
                answer += "**Product Breakdown:**\n"
                for p in products:
                    answer += f"- {p.get('name', 'Unknown')}: ${p.get('dbu', 0):,.0f}\n"
        else:
            answer += "No detailed account data loaded. Try refreshing the dashboard.\n"
        
        return answer
    
    async def _query_databricks_for_product(self, account_name: str, product_keywords: List[str]) -> Dict:
        """Query Databricks for specific product usage."""
        if not self.databricks_client:
            return {"error": "No Databricks connection"}
        
        try:
            # Build a query to check for product usage
            keyword_patterns = " OR ".join([f"sku LIKE '%{kw}%'" for kw in product_keywords])
            
            sql = f"""
            SELECT 
                sku,
                SUM(usage_dollars) as total_dbu,
                COUNT(*) as usage_count,
                MIN(date) as first_usage,
                MAX(date) as last_usage
            FROM main.fin_live_gold.paid_usage_metering
            WHERE sfdc_account_name = '{account_name}'
              AND ({keyword_patterns})
              AND date >= current_date - 90
            GROUP BY sku
            ORDER BY total_dbu DESC
            LIMIT 10
            """
            
            results = await self.databricks_client.execute_query(sql)
            return {"data": results, "account": account_name}
        except Exception as e:
            logger.error(f"Databricks query error: {e}")
            return {"error": str(e)}
    
    async def answer_product_question(self, question: str) -> str:
        """Answer questions about specific products/SKUs for accounts."""
        question_lower = question.lower()
        
        # Find the account
        account_name = None
        for search_term, canonical_name in ACCOUNT_MAPPINGS.items():
            if search_term in question_lower:
                account_name = canonical_name
                break
        
        if not account_name:
            return "Please specify an account: Capital One, Citi, Bank of America, or Wells Fargo."
        
        # Find the product being asked about
        product_found = None
        product_keywords = []
        for product_name, keywords in PRODUCT_KEYWORDS.items():
            if product_name in question_lower:
                product_found = product_name
                product_keywords = keywords
                break
        
        # Also check for common variations
        if not product_found:
            if "serverless" in question_lower or "sql" in question_lower:
                product_found = "serverless sql"
                product_keywords = PRODUCT_KEYWORDS["serverless sql"]
            elif "warehouse" in question_lower:
                product_found = "sql warehouse"
                product_keywords = PRODUCT_KEYWORDS["sql warehouse"]
        
        if not self.databricks_client:
            return f"I need a Databricks connection to check {product_found or 'product'} usage for {account_name}."
        
        # Query Databricks
        result = await self._query_databricks_for_product(account_name, product_keywords or [""])
        
        if "error" in result:
            return f"Error querying data: {result['error']}"
        
        data = result.get("data", [])
        
        if not data:
            # Try a broader search
            sql = f"""
            SELECT DISTINCT sku, SUM(usage_dollars) as total_dbu
            FROM main.fin_live_gold.paid_usage_metering
            WHERE sfdc_account_name = '{account_name}'
              AND date >= current_date - 90
            GROUP BY sku
            ORDER BY total_dbu DESC
            LIMIT 20
            """
            try:
                all_skus = await self.databricks_client.execute_query(sql)
                
                # Filter for relevant SKUs
                relevant_skus = [s for s in all_skus if any(
                    kw.lower() in s.get('sku', '').lower() 
                    for kw in (product_keywords or ['sql', 'serverless'])
                )]
                
                if relevant_skus:
                    answer = f"📊 **{account_name} - {product_found or 'SQL'} Usage (Last 90 Days):**\n\n"
                    for sku in relevant_skus[:5]:
                        answer += f"- **{sku['sku']}**: ${float(sku['total_dbu'] or 0):,.2f}\n"
                    return answer
                else:
                    # Show what SKUs they do have
                    answer = f"🔍 **{account_name}** doesn't appear to have **{product_found or 'serverless SQL'}** usage in the last 90 days.\n\n"
                    answer += "**Their top SKUs are:**\n"
                    for sku in all_skus[:5]:
                        answer += f"- {sku['sku']}: ${float(sku['total_dbu'] or 0):,.2f}\n"
                    return answer
                    
            except Exception as e:
                return f"Error querying data: {e}"
        
        # Format the response
        total_dbu = sum(float(d.get('total_dbu', 0) or 0) for d in data)
        
        answer = f"✅ **Yes, {account_name} uses {product_found or 'this product'}!**\n\n"
        answer += f"**Last 90 Days Usage:**\n"
        for d in data:
            answer += f"- **{d['sku']}**: ${float(d['total_dbu'] or 0):,.2f} ({d['usage_count']} records)\n"
            answer += f"  First: {d['first_usage'][:10]} | Last: {d['last_usage'][:10]}\n"
        answer += f"\n**Total {product_found or ''} $DBU:** ${total_dbu:,.2f}"
        
        return answer
    
    def _answer_general(self, question: str, context: Dict[str, Any]) -> str:
        """Generate a general answer when question type isn't matched."""
        accounts = context.get("accounts", [])
        target = context.get("target_progress", {})
        
        total_dbu = sum(a.get("dbu_consumption", {}).get("current", 0) for a in accounts)
        total_pipeline = sum(a.get("pipeline_value", 0) for a in accounts)
        
        answer = "📊 **Quick Summary of Your Key Accounts:**\n\n"
        answer += f"- **Total DBU Consumption:** {total_dbu:,} DBUs across 4 accounts\n"
        answer += f"- **Total Pipeline:** ${total_pipeline:,}\n"
        answer += f"- **Target Attainment:** {target.get('percent_complete', 0):.1f}%\n\n"
        
        answer += "**Ask me about:**\n"
        answer += "- Week over week DBU changes by use case\n"
        answer += "- Which products increased/decreased monthly\n"
        answer += "- Accounts generating pipeline\n"
        answer += "- Your target tracking progress\n"
        answer += "- Specific account details (Capital One, Citi, BofA, Wells Fargo)\n"
        answer += "- **Deep analysis**: 'Can [use case] be accelerated?' or 'What's blocking [account]?'"
        
        return answer

    # ============================================
    # Deep Reasoning Methods
    # ============================================
    
    async def get_use_case_details(self, account_name: str = None, use_case_name: str = None) -> List[Dict]:
        """Fetch detailed use case data including next steps for reasoning."""
        if not self.databricks_client:
            return []
        
        account_filter = f"AND account_name = '{account_name}'" if account_name else ""
        uc_filter = f"AND usecase_name LIKE '%{use_case_name}%'" if use_case_name else ""
        
        # Deduplicated query - get only unique use cases from latest snapshot
        sql = f"""
        WITH latest_snapshot AS (
            SELECT MAX(snapshot_date) as max_date FROM main.gtm_data.core_usecase_conversion
        ),
        deduped AS (
            SELECT 
                *,
                ROW_NUMBER() OVER (PARTITION BY usecase_id ORDER BY snapshot_date DESC) as rn
            FROM main.gtm_data.core_usecase_conversion
            WHERE snapshot_date = (SELECT max_date FROM latest_snapshot)
              {account_filter}
              {uc_filter}
              AND stage_name_ui NOT IN ('Lost', 'Disqualified')
              AND (live_date IS NULL OR live_date > current_date)
              AND estimated_quarterly_dollar_dbus > 0
        )
        SELECT 
            usecase_id,
            usecase_name,
            account_name,
            stage_name_ui as stage,
            stage_number,
            use_case_product as product,
            estimated_quarterly_dollar_dbus as est_dbu,
            target_live_date,
            scoping_date,
            evaluating_date,
            confirming_date,
            onboarding_date,
            demand_plan_next_steps as next_steps,
            usecase_owner,
            sa,
            xdr_name,
            is_migration_usecase
        FROM deduped
        WHERE rn = 1
        ORDER BY estimated_quarterly_dollar_dbus DESC
        LIMIT 20
        """
        
        try:
            return await self.databricks_client.execute_query(sql)
        except Exception as e:
            logger.error(f"Error fetching use case details: {e}")
            return []
    
    async def analyze_use_case_acceleration(self, question: str) -> str:
        """
        Deep reasoning about whether use cases can be accelerated.
        
        Analyzes:
        - Current stage and progression dates
        - Blockers mentioned in next_steps
        - Resource constraints
        - Timeline feasibility
        """
        question_lower = question.lower()
        
        # Find account name
        account_name = None
        for search_term, canonical_name in ACCOUNT_MAPPINGS.items():
            if search_term in question_lower:
                account_name = canonical_name
                break
        
        # Detect use case type filters
        uc_type_filters = self._detect_use_case_type(question_lower)
        
        # Detect if asking about specific number of use cases
        import re
        num_match = re.search(r'(\d+)\s*(use case|uc)', question_lower)
        target_count = int(num_match.group(1)) if num_match else None
        
        # Fetch use case data
        use_cases = await self.get_use_case_details(account_name=account_name)
        
        if not use_cases:
            return f"I couldn't find active use cases for analysis. Make sure to specify an account (Capital One, Citi, Bank of America, Wells Fargo)."
        
        # Filter use cases by type if specified
        if uc_type_filters:
            filtered_ucs = []
            for uc in use_cases:
                uc_name = (uc.get('usecase_name') or '').lower()
                uc_product = (uc.get('product') or '').lower()
                next_steps = (uc.get('next_steps') or '').lower()
                
                for filter_kw in uc_type_filters:
                    if filter_kw in uc_name or filter_kw in uc_product or filter_kw in next_steps:
                        filtered_ucs.append(uc)
                        break
            
            if filtered_ucs:
                use_cases = filtered_ucs
        
        # Use OpenAI for deep reasoning if available
        if not self.mock_mode and self.api_key:
            return await self._gpt_analyze_acceleration(question, use_cases)
        
        # Smart mock analysis with context
        return self._mock_analyze_acceleration(question, use_cases, uc_type_filters, target_count)
    
    def _detect_use_case_type(self, question: str) -> List[str]:
        """Detect what type of use cases the user is asking about."""
        type_mappings = {
            "security": ["security", "ciso", "compliance", "audit", "risk", "fraud"],
            "ml": ["ml", "machine learning", "ai", "genai", "gen ai", "model", "mlx", "mosaic"],
            "data": ["data", "etl", "pipeline", "ingestion", "warehouse", "lake"],
            "analytics": ["analytics", "bi", "reporting", "dashboard"],
            "migration": ["migration", "migrate", "unity catalog", "uc"],
            "streaming": ["streaming", "real-time", "realtime"],
        }
        
        filters = []
        for category, keywords in type_mappings.items():
            if any(kw in question for kw in keywords):
                filters.extend(keywords)
        
        return filters
    
    async def _gpt_analyze_acceleration(self, question: str, use_cases: List[Dict]) -> str:
        """Use GPT-4 for deep reasoning about use case acceleration."""
        try:
            import openai
            client = openai.OpenAI(api_key=self.api_key)
            
            # Build context with use case data
            uc_context = json.dumps(use_cases[:10], indent=2, default=str)
            
            system_prompt = """You are a strategic sales analyst at Databricks analyzing use cases in the sales pipeline.
            
Your task is to provide deep, actionable insights about whether use cases can be accelerated.

When analyzing acceleration potential, consider:
1. **Blockers** in the next_steps field (technical issues, customer delays, resource constraints)
2. **Stage progression** - how long between stages? Any stalls?
3. **Target dates** vs current progress
4. **Resource needs** - SA availability, XDR support, customer contacts
5. **Deal size** ($DBU) vs effort required

Provide specific, actionable recommendations. Be honest if acceleration is unlikely.

Format your response with:
- 🎯 **Summary** - Can it be accelerated? By how much?
- 🚧 **Blockers Identified** - What's slowing it down?
- ⚡ **Acceleration Opportunities** - Specific actions
- 👥 **Resource Recommendations** - Who/what would help
- ⚠️ **Risks** - What could go wrong
"""
            
            response = client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": f"Question: {question}\n\nUse Case Data:\n{uc_context}"}
                ],
                temperature=0.7,
                max_tokens=1500
            )
            
            return response.choices[0].message.content
            
        except Exception as e:
            logger.error(f"GPT analysis error: {e}")
            return self._mock_analyze_acceleration(question, use_cases)
    
    def _mock_analyze_acceleration(self, question: str, use_cases: List[Dict], 
                                     uc_type_filters: List[str] = None, target_count: int = None) -> str:
        """Smart mock analysis when OpenAI is not available."""
        if not use_cases:
            return "No use cases found for analysis."
        
        # Determine context for response
        type_context = ""
        if uc_type_filters:
            type_context = f" **{uc_type_filters[0].upper()}**" if uc_type_filters else ""
        
        # Analyze blockers from next_steps
        blockers_found = []
        acceleration_opportunities = []
        high_value_stuck = []
        
        blocker_keywords = {
            "blocked": "Technical blocker identified",
            "waiting": "Waiting on external dependency",
            "dependent on": "Waiting on external dependency",
            "pending": "Pending external action",
            "no update": "Potential stall - no recent progress",
            "customer blocker": "Customer-side impediment",
            "ciso": "Security/compliance approval needed",
            "security": "Security review required",
            "compliance": "Compliance approval needed",
            "access": "Access/permission issues",
            "sql": "Waiting for SQL feature availability",
            "uc ": "Unity Catalog dependency",
            "unity catalog": "Unity Catalog dependency",
            "holiday": "Seasonal slowdown",
            "reach out": "Needs proactive outreach",
            "6 months": "Long-term timeline set",
            "long term": "Long-term initiative",
            "certif": "Certification/approval pending",
            "approval": "Approval pending",
        }
        
        acceleration_keywords = {
            "meeting": "Active engagement - can be accelerated with follow-up",
            "testing": "In active testing - push for completion",
            "next step": "Clear action items defined",
            "poc": "POC in progress - dedicate resources to complete",
            "demo": "Demo/presentation opportunity",
            "pilot": "Pilot in progress",
            "progress": "Active progress being made",
            "green": "On track (green status)",
        }
        
        for uc in use_cases:
            next_steps = (uc.get('next_steps') or '').lower()
            est_dbu = float(uc.get('est_dbu') or 0)
            uc_name = uc.get('usecase_name', 'Unknown')[:50]
            stage = uc.get('stage', 'Unknown')
            
            # Check for blockers
            for keyword, meaning in blocker_keywords.items():
                if keyword in next_steps:
                    blockers_found.append({
                        'use_case': uc_name,
                        'blocker': meaning,
                        'dbu': est_dbu,
                        'stage': stage
                    })
                    break
            
            # Check for acceleration opportunities
            for keyword, meaning in acceleration_keywords.items():
                if keyword in next_steps:
                    acceleration_opportunities.append({
                        'use_case': uc_name,
                        'opportunity': meaning,
                        'dbu': est_dbu,
                        'stage': stage
                    })
                    break
            
            # High value stuck deals
            if est_dbu > 50000 and any(k in next_steps for k in ['blocked', 'waiting', 'no update']):
                high_value_stuck.append({
                    'use_case': uc_name,
                    'dbu': est_dbu,
                    'stage': stage,
                    'next_steps': uc.get('next_steps', '')[:200]
                })
        
        # Build focused, actionable response
        total_dbu = sum(float(uc.get('est_dbu') or 0) for uc in use_cases)
        
        # Get account name from first use case
        account_name = use_cases[0].get('account_name', 'the account') if use_cases else 'the account'
        
        # Header with context
        if type_context:
            answer = f"🎯 **{type_context.strip()} Use Cases at {account_name}**\n\n"
        else:
            answer = f"🎯 **Use Case Analysis for {account_name}**\n\n"
        
        # If asking about specific count, focus on those
        display_count = target_count if target_count else min(5, len(use_cases))
        focus_ucs = use_cases[:display_count]
        
        answer += f"📊 Found **{len(use_cases)}** matching use cases | Total: **${total_dbu:,.0f}**\n\n"
        
        # Detailed analysis for each focused use case
        answer += f"## Detailed Analysis (Top {len(focus_ucs)}):\n\n"
        
        for i, uc in enumerate(focus_ucs, 1):
            uc_name = uc.get('usecase_name', 'Unknown')[:50]
            est_dbu = float(uc.get('est_dbu') or 0)
            stage = uc.get('stage', 'Unknown')
            target_date = uc.get('target_live_date', 'Not set')
            owner = uc.get('usecase_owner', 'Unknown')
            next_steps = uc.get('next_steps') or 'No notes'
            
            answer += f"### {i}. {uc_name}\n"
            answer += f"**Value:** ${est_dbu:,.0f} | **Stage:** {stage} | **Target:** {target_date}\n"
            answer += f"**Owner:** {owner}\n\n"
            
            # Analyze this specific use case
            ns_lower = next_steps.lower()
            
            # Identify specific blockers
            uc_blockers = []
            uc_actions = []
            
            if 'ciso' in ns_lower or 'security' in ns_lower or 'certif' in ns_lower:
                uc_blockers.append("Security/CISO approval pending")
                uc_actions.append("Escalate to security team, request expedited review")
            if 'blocked' in ns_lower or 'waiting' in ns_lower or 'dependent' in ns_lower:
                uc_blockers.append("Waiting on external dependency")
                uc_actions.append("Identify dependency owner, set up direct communication")
            if 'approval' in ns_lower:
                uc_blockers.append("Internal approval required")
                uc_actions.append("Identify approvers, schedule approval meeting")
            if 'no update' in ns_lower:
                uc_blockers.append("Stalled - no recent activity")
                uc_actions.append("Schedule urgent re-engagement call with customer")
            if 'access' in ns_lower:
                uc_blockers.append("Access/permission issues")
                uc_actions.append("Work with customer IT to expedite access grants")
            
            # Identify acceleration signals
            if 'meeting' in ns_lower or 'progress' in ns_lower or 'green' in ns_lower:
                uc_actions.append("Active progress - schedule follow-up within 48hrs")
            if 'testing' in ns_lower or 'poc' in ns_lower:
                uc_actions.append("In POC/testing - dedicate SA time to complete faster")
            
            if uc_blockers:
                answer += "🚧 **Blockers:**\n"
                for b in uc_blockers:
                    answer += f"  - {b}\n"
            
            if uc_actions:
                answer += "⚡ **Actions to Accelerate:**\n"
                for a in uc_actions:
                    answer += f"  - {a}\n"
            
            # Show relevant excerpt from next_steps
            if next_steps and next_steps != 'No notes':
                excerpt = next_steps[:200].replace('\n', ' ')
                answer += f"\n📝 *Latest notes:* \"{excerpt}...\"\n"
            
            answer += "\n---\n\n"
        
        # Summary and specific recommendations
        answer += "## 🚀 Acceleration Plan\n\n"
        
        # Calculate if acceleration is feasible
        blocked_count = len(blockers_found)
        acceleratable = len(acceleration_opportunities)
        
        if blocked_count > 0:
            answer += f"**{blocked_count} use cases have blockers** that must be resolved first:\n"
            # Group blockers by type
            blocker_types = {}
            for b in blockers_found:
                bt = b['blocker']
                if bt not in blocker_types:
                    blocker_types[bt] = []
                blocker_types[bt].append(b)
            
            for bt, items in list(blocker_types.items())[:3]:
                answer += f"- **{bt}**: {len(items)} use case(s) | ${sum(x['dbu'] for x in items):,.0f}\n"
            answer += "\n"
        
        answer += "**Recommended Actions:**\n"
        
        # Specific, prioritized actions
        if any('ciso' in (uc.get('next_steps') or '').lower() for uc in use_cases):
            answer += "1. 🔴 **URGENT:** Request executive escalation for CISO/security approvals\n"
        if any('approval' in (uc.get('next_steps') or '').lower() for uc in use_cases):
            answer += "2. 🟠 Schedule approval board meeting within 1 week\n"
        if blocked_count > 0:
            answer += f"3. 🟡 Assign dedicated SA to work full-time on unblocking ${sum(b['dbu'] for b in blockers_found):,.0f} in pipeline\n"
        answer += f"4. 🟢 Daily standups with customer stakeholders for top {display_count} use cases\n"
        answer += f"5. 🔵 Set 2-week sprint goals for each use case with clear milestones\n"
        
        # Bottom line with specific timeline
        answer += "\n**🎯 Bottom Line:**\n"
        if acceleratable > 0 and blocked_count <= acceleratable:
            answer += f"With focused effort on the {blocked_count} blockers identified, "
            answer += f"**{min(target_count or acceleratable, len(use_cases))} use cases can realistically be accelerated by 4-6 weeks**. "
            answer += "Key is resolving security approvals and dedicating SA resources.\n"
        elif blocked_count > 0:
            answer += f"**{blocked_count} blockers need resolution first.** "
            answer += "Without executive escalation on security approvals, acceleration is unlikely. "
            answer += "Recommend leadership involvement to unblock.\n"
        else:
            answer += f"These use cases are progressing well. "
            answer += "Acceleration possible with increased customer engagement and dedicated resources.\n"
        
        return answer
    
    async def answer_deep_reasoning_question(self, question: str) -> str:
        """
        Handle deep reasoning questions about use cases and acceleration.
        """
        question_lower = question.lower()
        
        # Detect deep reasoning keywords
        acceleration_keywords = ["accelerat", "speed up", "faster", "earlier", "expedite", "push", "advance"]
        blocker_keywords = ["block", "stuck", "stall", "slow", "delay", "issue", "problem", "why"]
        analysis_keywords = ["analy", "reason", "deep", "detail", "next steps", "what's happening"]
        
        is_acceleration = any(kw in question_lower for kw in acceleration_keywords)
        is_blocker = any(kw in question_lower for kw in blocker_keywords)
        is_analysis = any(kw in question_lower for kw in analysis_keywords)
        
        if is_acceleration or is_blocker or is_analysis:
            return await self.analyze_use_case_acceleration(question)
        
        return None  # Not a deep reasoning question

