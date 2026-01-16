"""
Salesforce Client for Account Consumption Dashboard
Connects to Databricks Salesforce instance for pipeline & account data
"""

import os
import logging
import httpx
from typing import Dict, Any, List, Optional
from datetime import datetime

logger = logging.getLogger(__name__)


class SalesforceClient:
    """
    Client for Salesforce Lightning API.
    
    Salesforce URL: https://databricks.lightning.force.com
    
    Authentication options:
    1. OAuth 2.0 (recommended for production)
    2. Username/Password flow with security token
    3. Session ID (for development)
    """
    
    def __init__(self):
        self.base_url = os.getenv("SALESFORCE_URL", "https://databricks.lightning.force.com")
        self.instance_url = os.getenv("SALESFORCE_INSTANCE_URL", "")
        self.access_token = os.getenv("SALESFORCE_ACCESS_TOKEN", "")
        self.client_id = os.getenv("SALESFORCE_CLIENT_ID", "")
        self.client_secret = os.getenv("SALESFORCE_CLIENT_SECRET", "")
        self.username = os.getenv("SALESFORCE_USERNAME", "")
        self.password = os.getenv("SALESFORCE_PASSWORD", "")
        self.security_token = os.getenv("SALESFORCE_SECURITY_TOKEN", "")
        
        self._connected = False
        self._session = None
        
    def is_connected(self) -> bool:
        """Check if connected to Salesforce."""
        return self._connected or bool(self.access_token)
    
    async def _authenticate(self) -> bool:
        """Authenticate with Salesforce using OAuth 2.0."""
        if self.access_token:
            self._connected = True
            return True
            
        if not all([self.client_id, self.client_secret, self.username, self.password]):
            logger.warning("Salesforce credentials not configured - using mock data")
            return False
            
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"{self.base_url}/services/oauth2/token",
                    data={
                        "grant_type": "password",
                        "client_id": self.client_id,
                        "client_secret": self.client_secret,
                        "username": self.username,
                        "password": f"{self.password}{self.security_token}"
                    }
                )
                
                if response.status_code == 200:
                    data = response.json()
                    self.access_token = data["access_token"]
                    self.instance_url = data["instance_url"]
                    self._connected = True
                    logger.info("Successfully authenticated with Salesforce")
                    return True
                else:
                    logger.error(f"Salesforce auth failed: {response.text}")
                    return False
                    
        except Exception as e:
            logger.error(f"Salesforce authentication error: {e}")
            return False
    
    async def _query(self, soql: str) -> List[Dict]:
        """Execute a SOQL query."""
        if not self._connected:
            await self._authenticate()
            
        if not self.access_token:
            return []
            
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    f"{self.instance_url}/services/data/v58.0/query",
                    params={"q": soql},
                    headers={
                        "Authorization": f"Bearer {self.access_token}",
                        "Content-Type": "application/json"
                    }
                )
                
                if response.status_code == 200:
                    return response.json().get("records", [])
                else:
                    logger.error(f"SOQL query failed: {response.text}")
                    return []
                    
        except Exception as e:
            logger.error(f"SOQL query error: {e}")
            return []
    
    async def get_account_data(self, account_name: str) -> Dict[str, Any]:
        """
        Get account data from Salesforce.
        
        Returns pipeline value, opportunities, and account details.
        """
        if not self.is_connected():
            # Return mock data if not connected
            return self._get_mock_account_data(account_name)
        
        try:
            # Query for account and related opportunities
            soql = f"""
                SELECT Id, Name, 
                    (SELECT Amount, StageName, CloseDate FROM Opportunities WHERE IsClosed = false)
                FROM Account 
                WHERE Name LIKE '%{account_name}%'
                LIMIT 1
            """
            
            records = await self._query(soql)
            
            if records:
                account = records[0]
                opportunities = account.get("Opportunities", {}).get("records", [])
                pipeline_value = sum(opp.get("Amount", 0) or 0 for opp in opportunities)
                
                return {
                    "account_id": account.get("Id"),
                    "account_name": account.get("Name"),
                    "pipeline_value": pipeline_value,
                    "opportunities": opportunities
                }
            
            return self._get_mock_account_data(account_name)
            
        except Exception as e:
            logger.error(f"Error fetching account data: {e}")
            return self._get_mock_account_data(account_name)
    
    async def get_pipeline_by_account(self) -> List[Dict[str, Any]]:
        """
        Get pipeline data grouped by account.
        
        Returns use case counts and pipeline values for key accounts.
        """
        if not self.is_connected():
            return self._get_mock_pipeline()
        
        try:
            soql = """
                SELECT Account.Name, COUNT(Id) use_cases, SUM(Amount) pipeline_value, StageName
                FROM Opportunity
                WHERE Account.Name IN ('Capital One Bank', 'Citigroup', 'Bank of America', 'Wells Fargo')
                AND IsClosed = false
                GROUP BY Account.Name, StageName
            """
            
            records = await self._query(soql)
            
            if records:
                return [
                    {
                        "account_name": r.get("Name"),
                        "use_cases_count": r.get("use_cases", 0),
                        "pipeline_value": r.get("pipeline_value", 0),
                        "stage": r.get("StageName", "Unknown")
                    }
                    for r in records
                ]
            
            return self._get_mock_pipeline()
            
        except Exception as e:
            logger.error(f"Error fetching pipeline: {e}")
            return self._get_mock_pipeline()
    
    def _get_mock_account_data(self, account_name: str) -> Dict[str, Any]:
        """Generate mock account data."""
        import random
        return {
            "account_id": f"SF-{hash(account_name) % 10000:04d}",
            "account_name": account_name,
            "pipeline_value": random.randint(500000, 3500000),
            "opportunities": []
        }
    
    def _get_mock_pipeline(self) -> List[Dict[str, Any]]:
        """Generate mock pipeline data."""
        return [
            {"account_name": "Capital One Bank", "use_cases_count": 12, "pipeline_value": 2800000, "stage": "Negotiation"},
            {"account_name": "Citi", "use_cases_count": 8, "pipeline_value": 1950000, "stage": "Proposal"},
            {"account_name": "Bank of America", "use_cases_count": 15, "pipeline_value": 3200000, "stage": "Discovery"},
            {"account_name": "Wells Fargo", "use_cases_count": 6, "pipeline_value": 1400000, "stage": "Qualification"},
        ]

