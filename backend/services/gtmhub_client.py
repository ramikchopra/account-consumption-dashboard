"""
GTMHub Client for Account Consumption Dashboard
Connects to GTM Analytics Databricks App for consumption metrics
"""

import os
import logging
import httpx
from typing import Dict, Any, List
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class GTMHubClient:
    """
    Client for GTM Analytics Databricks App.
    
    GTMHub URL: https://gtm-analytics-2548836972759138.18.azure.databricksapps.com
    
    This connects to the Databricks GTM Analytics app which provides:
    - DBU consumption metrics
    - Product usage data  
    - Target tracking
    - Use case analytics
    """
    
    def __init__(self):
        self.base_url = os.getenv(
            "GTMHUB_URL", 
            "https://gtm-analytics-2548836972759138.18.azure.databricksapps.com"
        )
        self.api_token = os.getenv("GTMHUB_API_TOKEN", "")
        self.workspace_token = os.getenv("DATABRICKS_TOKEN", "")
        
        self._connected = False
        
    def is_connected(self) -> bool:
        """Check if connected to GTMHub."""
        return self._connected or bool(self.api_token) or bool(self.workspace_token)
    
    async def _request(self, endpoint: str, method: str = "GET", data: Dict = None) -> Dict:
        """Make an authenticated request to GTMHub."""
        token = self.api_token or self.workspace_token
        
        if not token:
            logger.warning("GTMHub token not configured - using mock data")
            return {}
        
        try:
            async with httpx.AsyncClient() as client:
                headers = {
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json"
                }
                
                url = f"{self.base_url}/api{endpoint}"
                
                if method == "GET":
                    response = await client.get(url, headers=headers)
                else:
                    response = await client.post(url, headers=headers, json=data)
                
                if response.status_code == 200:
                    self._connected = True
                    return response.json()
                else:
                    logger.error(f"GTMHub request failed: {response.status_code} - {response.text}")
                    return {}
                    
        except Exception as e:
            logger.error(f"GTMHub request error: {e}")
            return {}
    
    async def get_account_consumption(self, account_name: str) -> Dict[str, Any]:
        """
        Get DBU consumption data for an account.
        
        Returns current and previous period DBU usage,
        active use cases, and product breakdown.
        """
        if not self.is_connected():
            return self._get_mock_consumption(account_name)
        
        try:
            data = await self._request(f"/consumption/account?name={account_name}")
            
            if data:
                return {
                    "current_dbu": data.get("current_period_dbu", 0),
                    "previous_dbu": data.get("previous_period_dbu", 0),
                    "active_use_cases": data.get("active_use_cases", 0),
                    "products": data.get("product_breakdown", [])
                }
            
            return self._get_mock_consumption(account_name)
            
        except Exception as e:
            logger.error(f"Error fetching consumption: {e}")
            return self._get_mock_consumption(account_name)
    
    async def get_dbu_by_usecase(self) -> List[Dict[str, Any]]:
        """
        Get week-over-week DBU by use case.
        
        Returns DBU consumption grouped by use case with WoW changes.
        """
        if not self.is_connected():
            return self._get_mock_dbu_by_usecase()
        
        try:
            data = await self._request("/consumption/by-usecase")
            
            if data and "use_cases" in data:
                return [
                    {
                        "use_case": uc.get("name"),
                        "current_week_dbu": uc.get("current_week"),
                        "previous_week_dbu": uc.get("previous_week"),
                        "wow_change_percent": round(
                            (uc.get("current_week", 0) - uc.get("previous_week", 0)) / 
                            uc.get("previous_week", 1) * 100, 1
                        )
                    }
                    for uc in data["use_cases"]
                ]
            
            return self._get_mock_dbu_by_usecase()
            
        except Exception as e:
            logger.error(f"Error fetching DBU by use case: {e}")
            return self._get_mock_dbu_by_usecase()
    
    async def get_product_usage(self) -> List[Dict[str, Any]]:
        """
        Get monthly product usage trends.
        
        Returns product-level consumption with MoM changes.
        """
        if not self.is_connected():
            return self._get_mock_product_usage()
        
        try:
            data = await self._request("/consumption/by-product")
            
            if data and "products" in data:
                return [
                    {
                        "product": p.get("name"),
                        "current_month": p.get("current_month"),
                        "previous_month": p.get("previous_month"),
                        "mom_change_percent": round(
                            (p.get("current_month", 0) - p.get("previous_month", 0)) / 
                            p.get("previous_month", 1) * 100, 1
                        ),
                        "trend": "up" if p.get("current_month", 0) > p.get("previous_month", 0) else "down"
                    }
                    for p in data["products"]
                ]
            
            return self._get_mock_product_usage()
            
        except Exception as e:
            logger.error(f"Error fetching product usage: {e}")
            return self._get_mock_product_usage()
    
    async def get_target_progress(self) -> Dict[str, Any]:
        """
        Get progress against quota/target.
        
        Returns current attainment vs target with on-track status.
        """
        if not self.is_connected():
            return self._get_mock_target_progress()
        
        try:
            data = await self._request("/targets/progress")
            
            if data:
                target = data.get("target", 0)
                current = data.get("current", 0)
                return {
                    "target": target,
                    "current": current,
                    "percent_complete": round(current / target * 100, 1) if target > 0 else 0,
                    "gap": target - current,
                    "on_track": data.get("on_track", False)
                }
            
            return self._get_mock_target_progress()
            
        except Exception as e:
            logger.error(f"Error fetching target progress: {e}")
            return self._get_mock_target_progress()
    
    # Mock data methods
    def _get_mock_consumption(self, account_name: str) -> Dict[str, Any]:
        """Generate mock consumption data."""
        import random
        
        account_factors = {
            "Capital One": 1.2,
            "Citi": 0.9,
            "Bank of America": 1.4,
            "Wells Fargo": 1.0
        }
        
        factor = 1.0
        for key, val in account_factors.items():
            if key.lower() in account_name.lower():
                factor = val
                break
        
        base_dbu = int(40000 * factor)
        
        return {
            "current_dbu": base_dbu + random.randint(-5000, 8000),
            "previous_dbu": base_dbu + random.randint(-5000, 3000),
            "active_use_cases": random.randint(5, 20),
            "products": [
                {"name": "Delta Lake", "dbu": int(base_dbu * 0.35)},
                {"name": "ML Runtime", "dbu": int(base_dbu * 0.25)},
                {"name": "SQL Warehouse", "dbu": int(base_dbu * 0.30)},
                {"name": "Workflows", "dbu": int(base_dbu * 0.10)},
            ]
        }
    
    def _get_mock_dbu_by_usecase(self) -> List[Dict[str, Any]]:
        """Generate mock DBU by use case."""
        use_cases = [
            ("Data Engineering", 125000, 118000),
            ("ML/AI Training", 85000, 72000),
            ("BI & Analytics", 95000, 98000),
            ("Real-time Streaming", 45000, 38000),
            ("Data Science", 62000, 58000),
            ("ETL Modernization", 78000, 82000),
        ]
        
        return [
            {
                "use_case": uc[0],
                "current_week_dbu": uc[1],
                "previous_week_dbu": uc[2],
                "wow_change_percent": round((uc[1] - uc[2]) / uc[2] * 100, 1)
            }
            for uc in use_cases
        ]
    
    def _get_mock_product_usage(self) -> List[Dict[str, Any]]:
        """Generate mock product usage."""
        products = [
            ("Delta Lake", 450000, 420000),
            ("Unity Catalog", 180000, 145000),
            ("ML Runtime", 320000, 310000),
            ("SQL Warehouse", 520000, 540000),
            ("Workflows", 210000, 195000),
            ("Model Serving", 95000, 78000),
        ]
        
        return [
            {
                "product": p[0],
                "current_month": p[1],
                "previous_month": p[2],
                "mom_change_percent": round((p[1] - p[2]) / p[2] * 100, 1),
                "trend": "up" if p[1] > p[2] else "down"
            }
            for p in products
        ]
    
    def _get_mock_target_progress(self) -> Dict[str, Any]:
        """Generate mock target progress."""
        target = 15000000
        current = 11250000
        return {
            "target": target,
            "current": current,
            "percent_complete": round(current / target * 100, 1),
            "gap": target - current,
            "on_track": True
        }

