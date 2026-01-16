"""
Salesforce OAuth Handler
Implements OAuth 2.0 Web Server Flow for Salesforce authentication
"""

import os
import logging
import httpx
import secrets
from typing import Optional, Dict
from urllib.parse import urlencode
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class SalesforceOAuth:
    """
    Handles Salesforce OAuth 2.0 authentication flow.
    
    Flow:
    1. User clicks "Connect Salesforce" → redirected to Salesforce login
    2. User authorizes the app → Salesforce redirects back with auth code
    3. We exchange auth code for access token
    4. Access token is stored and used for API calls
    """
    
    # Salesforce OAuth endpoints
    AUTHORIZE_URL = "https://login.salesforce.com/services/oauth2/authorize"
    TOKEN_URL = "https://login.salesforce.com/services/oauth2/token"
    
    def __init__(self):
        self.client_id = os.getenv("SALESFORCE_CLIENT_ID", "")
        self.client_secret = os.getenv("SALESFORCE_CLIENT_SECRET", "")
        self.redirect_uri = os.getenv("SALESFORCE_REDIRECT_URI", "http://localhost:8001/oauth/salesforce/callback")
        
        # Token storage (in production, use secure storage like Redis or database)
        self._access_token: Optional[str] = None
        self._refresh_token: Optional[str] = None
        self._instance_url: Optional[str] = None
        self._token_expires: Optional[datetime] = None
        self._state: Optional[str] = None
        
        # Check for pre-configured token
        if os.getenv("SALESFORCE_ACCESS_TOKEN"):
            self._access_token = os.getenv("SALESFORCE_ACCESS_TOKEN")
            self._instance_url = os.getenv("SALESFORCE_INSTANCE_URL", "https://databricks.my.salesforce.com")
    
    @property
    def is_configured(self) -> bool:
        """Check if OAuth is configured with client credentials."""
        return bool(self.client_id and self.client_secret)
    
    @property
    def is_authenticated(self) -> bool:
        """Check if we have a valid access token."""
        if not self._access_token:
            return False
        if self._token_expires and datetime.now() > self._token_expires:
            return False
        return True
    
    @property
    def access_token(self) -> Optional[str]:
        return self._access_token
    
    @property
    def instance_url(self) -> Optional[str]:
        return self._instance_url
    
    def get_authorization_url(self) -> str:
        """
        Generate the Salesforce authorization URL.
        User should be redirected to this URL to start OAuth flow.
        """
        # Generate a random state to prevent CSRF
        self._state = secrets.token_urlsafe(32)
        
        params = {
            "response_type": "code",
            "client_id": self.client_id,
            "redirect_uri": self.redirect_uri,
            "scope": "api refresh_token",
            "state": self._state,
            "prompt": "login consent"  # Always show login page
        }
        
        return f"{self.AUTHORIZE_URL}?{urlencode(params)}"
    
    async def exchange_code_for_token(self, code: str, state: str) -> Dict:
        """
        Exchange authorization code for access token.
        
        Args:
            code: Authorization code from Salesforce callback
            state: State parameter to verify (prevents CSRF)
            
        Returns:
            Dict with token info or error
        """
        # Verify state matches
        if state != self._state:
            logger.error("OAuth state mismatch - possible CSRF attack")
            return {"error": "State mismatch", "success": False}
        
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    self.TOKEN_URL,
                    data={
                        "grant_type": "authorization_code",
                        "code": code,
                        "client_id": self.client_id,
                        "client_secret": self.client_secret,
                        "redirect_uri": self.redirect_uri
                    },
                    headers={"Content-Type": "application/x-www-form-urlencoded"}
                )
                
                if response.status_code == 200:
                    data = response.json()
                    
                    # Store tokens
                    self._access_token = data.get("access_token")
                    self._refresh_token = data.get("refresh_token")
                    self._instance_url = data.get("instance_url")
                    
                    # Set expiration (Salesforce tokens typically last 2 hours)
                    self._token_expires = datetime.now() + timedelta(hours=2)
                    
                    logger.info(f"Successfully authenticated with Salesforce: {self._instance_url}")
                    
                    return {
                        "success": True,
                        "instance_url": self._instance_url,
                        "expires_in": data.get("expires_in", 7200)
                    }
                else:
                    error_data = response.json()
                    logger.error(f"Token exchange failed: {error_data}")
                    return {
                        "success": False,
                        "error": error_data.get("error_description", "Token exchange failed")
                    }
                    
        except Exception as e:
            logger.error(f"OAuth token exchange error: {e}")
            return {"success": False, "error": str(e)}
    
    async def refresh_access_token(self) -> bool:
        """
        Refresh the access token using the refresh token.
        
        Returns:
            True if refresh successful, False otherwise
        """
        if not self._refresh_token:
            logger.warning("No refresh token available")
            return False
        
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    self.TOKEN_URL,
                    data={
                        "grant_type": "refresh_token",
                        "refresh_token": self._refresh_token,
                        "client_id": self.client_id,
                        "client_secret": self.client_secret
                    },
                    headers={"Content-Type": "application/x-www-form-urlencoded"}
                )
                
                if response.status_code == 200:
                    data = response.json()
                    self._access_token = data.get("access_token")
                    self._token_expires = datetime.now() + timedelta(hours=2)
                    logger.info("Successfully refreshed Salesforce token")
                    return True
                else:
                    logger.error(f"Token refresh failed: {response.text}")
                    return False
                    
        except Exception as e:
            logger.error(f"Token refresh error: {e}")
            return False
    
    def clear_tokens(self):
        """Clear stored tokens (logout)."""
        self._access_token = None
        self._refresh_token = None
        self._instance_url = None
        self._token_expires = None
        self._state = None
        logger.info("Salesforce tokens cleared")
    
    def get_status(self) -> Dict:
        """Get current authentication status."""
        return {
            "configured": self.is_configured,
            "authenticated": self.is_authenticated,
            "instance_url": self._instance_url,
            "expires": self._token_expires.isoformat() if self._token_expires else None
        }


# Singleton instance
_oauth_instance: Optional[SalesforceOAuth] = None

def get_salesforce_oauth() -> SalesforceOAuth:
    """Get the singleton SalesforceOAuth instance."""
    global _oauth_instance
    if _oauth_instance is None:
        _oauth_instance = SalesforceOAuth()
    return _oauth_instance

