"""
Databricks SQL Client for Account Consumption Dashboard
Queries Delta tables for Salesforce and consumption data
"""

import os
import logging
import httpx
from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class DatabricksClient:
    """
    Client for querying Databricks Delta tables via SQL API.
    
    Connects to: https://adb-2548836972759138.18.azuredatabricks.net
    Table: main.fin_live_gold.paid_usage_metering
    """
    
    def __init__(self):
        self.workspace_url = os.getenv(
            "DATABRICKS_WORKSPACE_URL", 
            "https://adb-2548836972759138.18.azuredatabricks.net"
        ).rstrip('/')
        self.token = os.getenv("DATABRICKS_TOKEN", "")
        self.warehouse_id = os.getenv("DATABRICKS_WAREHOUSE_ID", "")
        
        # Main table for consumption data
        self.consumption_table = os.getenv(
            "DATABRICKS_CONSUMPTION_TABLE",
            "main.fin_live_gold.paid_usage_metering"
        )
        
        # Key accounts to track (exact names from Salesforce)
        self.key_accounts = [
            "Capital One Financial",
            "Citigroup",
            "Bank of America", 
            "Wells Fargo"
        ]
        
        self._connected = False
        self._warehouse_discovered = False
        
    def is_connected(self) -> bool:
        """Check if connected to Databricks."""
        return bool(self.token) and self._connected
    
    async def _discover_warehouse(self) -> Optional[str]:
        """Discover an available SQL warehouse."""
        if self.warehouse_id:
            return self.warehouse_id
            
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.get(
                    f"{self.workspace_url}/api/2.0/sql/warehouses",
                    headers={
                        "Authorization": f"Bearer {self.token}",
                        "Content-Type": "application/json"
                    }
                )
                
                if response.status_code == 200:
                    data = response.json()
                    warehouses = data.get("warehouses", [])
                    
                    # Find a running warehouse
                    for wh in warehouses:
                        if wh.get("state") == "RUNNING":
                            self.warehouse_id = wh.get("id")
                            logger.info(f"Using SQL warehouse: {wh.get('name')} ({self.warehouse_id})")
                            return self.warehouse_id
                    
                    # If none running, use first available
                    if warehouses:
                        self.warehouse_id = warehouses[0].get("id")
                        logger.info(f"Using SQL warehouse: {warehouses[0].get('name')} ({self.warehouse_id})")
                        return self.warehouse_id
                        
                logger.warning(f"Could not discover warehouse: {response.status_code}")
                return None
                
        except Exception as e:
            logger.error(f"Error discovering warehouse: {e}")
            return None
    
    async def execute_query(self, sql: str) -> List[Dict]:
        """
        Execute a SQL query against Databricks.
        
        Returns list of result rows as dicts.
        """
        if not self.token:
            logger.warning("No Databricks token configured")
            return []
        
        # Discover warehouse if needed
        if not self.warehouse_id:
            await self._discover_warehouse()
            
        if not self.warehouse_id:
            logger.error("No SQL warehouse available")
            return []
        
        try:
            async with httpx.AsyncClient(timeout=120.0) as client:
                headers = {
                    "Authorization": f"Bearer {self.token}",
                    "Content-Type": "application/json"
                }
                
                # Execute statement with max allowed wait
                response = await client.post(
                    f"{self.workspace_url}/api/2.0/sql/statements",
                    headers=headers,
                    json={
                        "warehouse_id": self.warehouse_id,
                        "statement": sql,
                        "wait_timeout": "50s"
                    }
                )
                
                if response.status_code == 200:
                    data = response.json()
                    self._connected = True
                    
                    status = data.get("status", {}).get("state")
                    statement_id = data.get("statement_id")
                    
                    # Poll if still running
                    poll_count = 0
                    while status in ["PENDING", "RUNNING"] and poll_count < 6:
                        import asyncio
                        await asyncio.sleep(5)
                        poll_response = await client.get(
                            f"{self.workspace_url}/api/2.0/sql/statements/{statement_id}",
                            headers=headers
                        )
                        if poll_response.status_code == 200:
                            data = poll_response.json()
                            status = data.get("status", {}).get("state")
                        poll_count += 1
                    
                    if status == "SUCCEEDED":
                        # Parse results
                        manifest = data.get("manifest", {})
                        columns = [col["name"] for col in manifest.get("schema", {}).get("columns", [])]
                        
                        result = data.get("result", {})
                        rows = result.get("data_array", [])
                        
                        # Convert to list of dicts
                        return [dict(zip(columns, row)) for row in rows]
                    
                    elif status == "FAILED":
                        error = data.get("status", {}).get("error", {})
                        logger.error(f"Query failed: {error.get('message', 'Unknown error')}")
                        return []
                    
                    elif status == "PENDING" or status == "RUNNING":
                        logger.warning(f"Query still running after polling - statement: {statement_id}")
                        return []
                else:
                    logger.error(f"Query request failed: {response.status_code} - {response.text}")
                    return []
                    
        except Exception as e:
            logger.error(f"Query execution error: {e}")
            return []
    
    async def get_table_schema(self, table_name: str) -> List[Dict]:
        """Get the schema of a table."""
        sql = f"DESCRIBE TABLE {table_name}"
        return await self.execute_query(sql)
    
    async def get_consumption_by_account(self, days: int = 30, start_date: str = None, end_date: str = None) -> List[Dict]:
        """
        Get DBU consumption by account.
        
        Returns consumption metrics for key accounts only.
        """
        # Build account filter with exact matches - ONLY 4 key accounts
        account_list = ", ".join([f"'{acc}'" for acc in self.key_accounts])
        
        # Calculate date range
        if start_date and end_date:
            date_filter = f"date >= '{start_date}' AND date <= '{end_date}'"
            period_days = days
        else:
            date_filter = f"date >= current_date - {days * 2}"
            period_days = days
        
        sql = f"""
        SELECT 
            sfdc_account_name as account_name,
            SUM(CASE WHEN date >= current_date - {period_days} THEN usage_dollars ELSE 0 END) as current_week,
            SUM(CASE WHEN date >= current_date - {period_days * 2} AND date < current_date - {period_days} THEN usage_dollars ELSE 0 END) as previous_week,
            COUNT(DISTINCT bu) as use_case_count,
            MAX(CASE WHEN sfdc_owner_name NOT LIKE '%Unassigned%' THEN sfdc_owner_name ELSE NULL END) as owner_name,
            MAX(sfdc_region_l1) as region
        FROM {self.consumption_table}
        WHERE sfdc_account_name IN ({account_list})
          AND {date_filter}
        GROUP BY sfdc_account_name
        ORDER BY current_week DESC
        """
        
        return await self.execute_query(sql)
    
    async def get_users_for_accounts(self) -> List[Dict]:
        """
        Get users from c360 list that are associated with key accounts.
        
        Joins user list with consumption data to find relevant users.
        """
        account_list = ", ".join([f"'{acc}'" for acc in self.key_accounts])
        
        sql = f"""
        SELECT DISTINCT
            u.user_string as user_email,
            c.sfdc_account_name as account_name,
            c.sfdc_owner_name as owner_name
        FROM main.gtm_data.c360_base_user_list_distinct u
        CROSS JOIN (
            SELECT DISTINCT sfdc_account_name, sfdc_owner_name
            FROM {self.consumption_table}
            WHERE sfdc_account_name IN ({account_list})
              AND date >= current_date - 30
        ) c
        WHERE LOWER(u.user_string) LIKE CONCAT('%', LOWER(REPLACE(c.sfdc_owner_name, ' ', '.')), '%')
        LIMIT 50
        """
        
        return await self.execute_query(sql)
    
    async def get_all_usecases_by_stage(self, fiscal_year: int = None) -> List[Dict]:
        """
        Get ALL use cases by stage, account, and quarter.
        Shows full pipeline progression across all stages.
        Deduplicates by usecase_id to avoid counting duplicates.
        EXCLUDES use cases that have already gone live (live_date in the past).
        Includes estimated_quarterly_dollar_dbus for $DBU estimates.
        """
        account_list = ", ".join([f"'{acc}'" for acc in self.key_accounts])
        
        if fiscal_year is None:
            from datetime import datetime
            fiscal_year = datetime.now().year
        
        sql = f"""
        WITH deduped AS (
            SELECT 
                account_name,
                usecase_id,
                stage_name_ui as stage,
                stage_number,
                estimated_quarterly_dollar_dbus,
                snapshot_date,
                live_date,
                YEAR(snapshot_date) as snap_year,
                CASE 
                    WHEN MONTH(snapshot_date) BETWEEN 1 AND 3 THEN 'Q1'
                    WHEN MONTH(snapshot_date) BETWEEN 4 AND 6 THEN 'Q2'
                    WHEN MONTH(snapshot_date) BETWEEN 7 AND 9 THEN 'Q3'
                    WHEN MONTH(snapshot_date) BETWEEN 10 AND 12 THEN 'Q4'
                END as snap_quarter,
                ROW_NUMBER() OVER (
                    PARTITION BY usecase_id, YEAR(snapshot_date), 
                    CASE 
                        WHEN MONTH(snapshot_date) BETWEEN 1 AND 3 THEN 'Q1'
                        WHEN MONTH(snapshot_date) BETWEEN 4 AND 6 THEN 'Q2'
                        WHEN MONTH(snapshot_date) BETWEEN 7 AND 9 THEN 'Q3'
                        WHEN MONTH(snapshot_date) BETWEEN 10 AND 12 THEN 'Q4'
                    END
                    ORDER BY snapshot_date DESC
                ) as rn
            FROM main.gtm_data.core_usecase_conversion
            WHERE account_name IN ({account_list})
              AND YEAR(snapshot_date) IN ({fiscal_year - 1}, {fiscal_year})
              AND (live_date IS NULL OR live_date > current_date)
              AND stage_name_ui NOT IN ('Lost', 'Disqualified')
              AND estimated_quarterly_dollar_dbus > 0
        )
        SELECT 
            account_name,
            stage,
            stage_number,
            snap_year as fiscal_year,
            snap_quarter as fiscal_quarter,
            COUNT(DISTINCT usecase_id) as use_case_count,
            SUM(estimated_quarterly_dollar_dbus) as estimated_dbu
        FROM deduped
        WHERE rn = 1
        GROUP BY 
            account_name, 
            stage, 
            stage_number,
            snap_year,
            snap_quarter
        ORDER BY account_name, fiscal_year, fiscal_quarter, stage_number
        """
        
        return await self.execute_query(sql)

    async def get_individual_usecases(self, fiscal_year: int = None) -> List[Dict]:
        """
        Get individual use cases with their estimated $DBU.
        Shows each unique use case separately for verification.
        Uses the latest snapshot only and deduplicates by usecase_id.
        EXCLUDES use cases that have already gone live (live_date in the past).
        """
        account_list = ", ".join([f"'{acc}'" for acc in self.key_accounts])
        
        sql = f"""
        WITH latest_snapshot AS (
            SELECT MAX(snapshot_date) as max_date
            FROM main.gtm_data.core_usecase_conversion
        ),
        latest_data AS (
            SELECT 
                c.account_name,
                c.usecase_id,
                c.usecase_name,
                c.stage_name_ui as stage,
                c.stage_number,
                c.estimated_quarterly_dollar_dbus as est_quarterly_dbu,
                c.usecase_owner,
                c.target_live_date,
                c.live_date,
                c.snapshot_date,
                ROW_NUMBER() OVER (PARTITION BY c.usecase_id ORDER BY c.snapshot_date DESC) as rn
            FROM main.gtm_data.core_usecase_conversion c
            CROSS JOIN latest_snapshot ls
            WHERE c.account_name IN ({account_list})
              AND c.snapshot_date = ls.max_date
              AND (c.live_date IS NULL OR c.live_date > current_date)
              AND c.stage_name_ui NOT IN ('Lost', 'Disqualified')
              AND c.estimated_quarterly_dollar_dbus > 0
        )
        SELECT 
            account_name,
            usecase_id,
            usecase_name,
            stage,
            stage_number,
            est_quarterly_dbu,
            usecase_owner,
            target_live_date,
            live_date,
            snapshot_date
        FROM latest_data
        WHERE rn = 1
        ORDER BY account_name, stage_number, est_quarterly_dbu DESC
        LIMIT 500
        """
        
        return await self.execute_query(sql)

    async def get_account_owners(self) -> List[Dict]:
        """
        Get account owners for the 4 key accounts.
        """
        account_list = ", ".join([f"'{acc}'" for acc in self.key_accounts])
        
        sql = f"""
        SELECT DISTINCT
            sfdc_account_name as account_name,
            sfdc_owner_name as owner_name,
            sfdc_region_l1 as region
        FROM {self.consumption_table}
        WHERE sfdc_account_name IN ({account_list})
          AND date >= current_date - 30
          AND sfdc_owner_name IS NOT NULL
          AND sfdc_owner_name != 'Unassigned AMER Emerging'
        ORDER BY sfdc_account_name
        """
        
        return await self.execute_query(sql)
    
    async def get_use_cases_by_quarter(self, fiscal_year: int = None) -> List[Dict]:
        """
        Get use case count and estimated $DBU by account broken down by fiscal quarters.
        
        Uses core_usecase_conversion table for pipeline use cases,
        with estimated_quarterly_dollar_dbus for $DBU estimates.
        EXCLUDES use cases that have already gone live (live_date in the past).
        
        Fiscal year runs January to January:
        - Q1: Jan-Mar
        - Q2: Apr-Jun  
        - Q3: Jul-Sep
        - Q4: Oct-Dec
        """
        account_list = ", ".join([f"'{acc}'" for acc in self.key_accounts])
        
        # Default to current fiscal year
        if fiscal_year is None:
            from datetime import datetime
            fiscal_year = datetime.now().year
        
        # Query for pipeline use cases by quarter (excluding already-live)
        sql = f"""
        WITH deduped AS (
            SELECT 
                account_name,
                usecase_id,
                stage_name_ui as stage,
                estimated_quarterly_dollar_dbus,
                snapshot_date,
                live_date,
                YEAR(snapshot_date) as snap_year,
                CASE 
                    WHEN MONTH(snapshot_date) BETWEEN 1 AND 3 THEN 'Q1'
                    WHEN MONTH(snapshot_date) BETWEEN 4 AND 6 THEN 'Q2'
                    WHEN MONTH(snapshot_date) BETWEEN 7 AND 9 THEN 'Q3'
                    WHEN MONTH(snapshot_date) BETWEEN 10 AND 12 THEN 'Q4'
                END as snap_quarter,
                ROW_NUMBER() OVER (
                    PARTITION BY usecase_id, YEAR(snapshot_date), 
                    CASE 
                        WHEN MONTH(snapshot_date) BETWEEN 1 AND 3 THEN 'Q1'
                        WHEN MONTH(snapshot_date) BETWEEN 4 AND 6 THEN 'Q2'
                        WHEN MONTH(snapshot_date) BETWEEN 7 AND 9 THEN 'Q3'
                        WHEN MONTH(snapshot_date) BETWEEN 10 AND 12 THEN 'Q4'
                    END
                    ORDER BY snapshot_date DESC
                ) as rn
            FROM main.gtm_data.core_usecase_conversion
            WHERE account_name IN ({account_list})
              AND YEAR(snapshot_date) IN ({fiscal_year - 1}, {fiscal_year})
              AND (live_date IS NULL OR live_date > current_date)
              AND stage_name_ui NOT IN ('Lost', 'Disqualified')
              AND estimated_quarterly_dollar_dbus > 0
        )
        SELECT 
            account_name,
            snap_year as fiscal_year,
            snap_quarter as fiscal_quarter,
            COUNT(DISTINCT usecase_id) as use_case_count,
            SUM(estimated_quarterly_dollar_dbus) as total_dbu
        FROM deduped
        WHERE rn = 1
        GROUP BY 
            account_name, 
            snap_year,
            snap_quarter
        ORDER BY account_name, fiscal_year, fiscal_quarter
        """
        
        return await self.execute_query(sql)
    
    async def get_dbu_by_use_case(self) -> List[Dict]:
        """
        Get DBU consumption by use case (bu field) for key accounts.
        
        Returns week-over-week usage by business unit/use case.
        """
        account_list = ", ".join([f"'{acc}'" for acc in self.key_accounts])
        
        sql = f"""
        SELECT 
            bu as use_case,
            SUM(CASE WHEN date >= current_date - 7 THEN usage_dollars ELSE 0 END) as current_week_dbu,
            SUM(CASE WHEN date >= current_date - 14 AND date < current_date - 7 THEN usage_dollars ELSE 0 END) as previous_week_dbu
        FROM {self.consumption_table}
        WHERE sfdc_account_name IN ({account_list})
          AND bu IS NOT NULL
        GROUP BY bu
        HAVING current_week_dbu > 0 OR previous_week_dbu > 0
        ORDER BY current_week_dbu DESC
        LIMIT 10
        """
        
        return await self.execute_query(sql)
    
    async def get_product_usage(self) -> List[Dict]:
        """
        Get product usage metrics for key accounts.
        
        Uses sku or product_type for product breakdown.
        """
        account_list = ", ".join([f"'{acc}'" for acc in self.key_accounts])
        
        sql = f"""
        SELECT 
            COALESCE(sku, product_type, 'Other') as product,
            SUM(CASE WHEN date >= current_date - 30 THEN usage_dollars ELSE 0 END) as current_month,
            SUM(CASE WHEN date >= current_date - 60 AND date < current_date - 30 THEN usage_dollars ELSE 0 END) as previous_month
        FROM {self.consumption_table}
        WHERE sfdc_account_name IN ({account_list})
        GROUP BY COALESCE(sku, product_type, 'Other')
        HAVING current_month > 0 OR previous_month > 0
        ORDER BY current_month DESC
        LIMIT 10
        """
        
        return await self.execute_query(sql)
    
    async def get_consumption_and_forecast(self) -> Dict:
        """
        Get current consumption (actuals) and forecasted consumption for all 4 accounts.
        
        Returns monthly data for:
        - Historical actuals (past 12 months)
        - Forecast (next 6 months based on trend)
        
        NOT including new use cases - only existing/live consumption.
        """
        account_list = ", ".join([f"'{acc}'" for acc in self.key_accounts])
        
        # Get monthly consumption for last 18 months
        sql = f"""
        WITH monthly_consumption AS (
            SELECT 
                sfdc_account_name as account_name,
                DATE_TRUNC('month', date) as month,
                SUM(usage_dollars) as monthly_dbu
            FROM {self.consumption_table}
            WHERE sfdc_account_name IN ({account_list})
              AND date >= ADD_MONTHS(current_date, -18)
            GROUP BY sfdc_account_name, DATE_TRUNC('month', date)
        ),
        -- Calculate growth rate from last 6 months for forecasting
        recent_growth AS (
            SELECT 
                account_name,
                AVG(monthly_dbu) as avg_monthly,
                -- Calculate average month-over-month growth rate
                (MAX(CASE WHEN month >= ADD_MONTHS(current_date, -3) THEN monthly_dbu END) -
                 MAX(CASE WHEN month >= ADD_MONTHS(current_date, -6) AND month < ADD_MONTHS(current_date, -3) THEN monthly_dbu END)) / 
                NULLIF(MAX(CASE WHEN month >= ADD_MONTHS(current_date, -6) AND month < ADD_MONTHS(current_date, -3) THEN monthly_dbu END), 0) as growth_rate
            FROM monthly_consumption
            GROUP BY account_name
        )
        SELECT 
            mc.account_name,
            mc.month,
            mc.monthly_dbu,
            rg.avg_monthly,
            COALESCE(rg.growth_rate, 0) as growth_rate
        FROM monthly_consumption mc
        LEFT JOIN recent_growth rg ON mc.account_name = rg.account_name
        ORDER BY mc.account_name, mc.month
        """
        
        results = await self.execute_query(sql)
        
        # Process results into structured format
        accounts_data = {}
        for row in results:
            acc = row.get('account_name', '')
            if acc not in accounts_data:
                accounts_data[acc] = {
                    'account_name': acc,
                    'actuals': [],
                    'avg_monthly': float(row.get('avg_monthly') or 0),
                    'growth_rate': float(row.get('growth_rate') or 0)
                }
            
            month_str = str(row.get('month', ''))[:10]
            monthly_dbu = float(row.get('monthly_dbu') or 0)
            accounts_data[acc]['actuals'].append({
                'month': month_str,
                'dbu': monthly_dbu
            })
        
        # Generate forecast for each account (next 6 months)
        from datetime import datetime
        from dateutil.relativedelta import relativedelta
        
        current_month = datetime.now().replace(day=1)
        
        for acc, data in accounts_data.items():
            # Get last 3 months average for baseline
            recent_actuals = data['actuals'][-3:] if data['actuals'] else []
            if recent_actuals:
                baseline = sum(a['dbu'] for a in recent_actuals) / len(recent_actuals)
            else:
                baseline = data['avg_monthly']
            
            # Cap growth rate at reasonable levels (-20% to +30%)
            growth_rate = max(-0.2, min(0.3, data['growth_rate']))
            
            # Generate 6-month forecast
            forecasts = []
            for i in range(1, 7):
                forecast_month = current_month + relativedelta(months=i)
                # Apply growth rate with decay
                forecast_value = baseline * (1 + growth_rate * (0.9 ** i))
                forecasts.append({
                    'month': forecast_month.strftime('%Y-%m-%d'),
                    'dbu': round(forecast_value, 2)
                })
            
            data['forecast'] = forecasts
        
        return {
            'accounts': list(accounts_data.values()),
            'generated_at': datetime.now().isoformat()
        }
    
    async def get_account_details(self, account_name: str) -> Dict:
        """Get detailed metrics for a specific account."""
        sql = f"""
        SELECT 
            sfdc_account_name,
            sfdc_region_l1,
            sfdc_region_l2,
            sfdc_owner_name,
            SUM(dbus) as total_dbus,
            COUNT(DISTINCT bu) as use_cases,
            MIN(date) as first_usage,
            MAX(date) as last_usage
        FROM {self.consumption_table}
        WHERE sfdc_account_name LIKE '%{account_name}%'
        GROUP BY sfdc_account_name, sfdc_region_l1, sfdc_region_l2, sfdc_owner_name
        LIMIT 1
        """
        
        results = await self.execute_query(sql)
        return results[0] if results else {}
    
    async def discover_columns(self) -> List[str]:
        """Discover available columns in the consumption table."""
        schema = await self.get_table_schema(self.consumption_table)
        return [row.get("col_name", "") for row in schema if row.get("col_name")]


# Singleton instance
_client_instance: Optional[DatabricksClient] = None

def get_databricks_client() -> DatabricksClient:
    """Get the singleton DatabricksClient instance."""
    global _client_instance
    if _client_instance is None:
        _client_instance = DatabricksClient()
    return _client_instance

