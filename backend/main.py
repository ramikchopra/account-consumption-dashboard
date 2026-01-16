"""
Account Consumption Dashboard - Backend API
Real-time metrics from Salesforce & GTMHub
"""

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, RedirectResponse, HTMLResponse
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta
from dotenv import load_dotenv
import uvicorn
import os
import logging
from pathlib import Path

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Import services
from services.salesforce_client import SalesforceClient
from services.gtmhub_client import GTMHubClient
from services.ai_analyst import AIAnalyst
from services.salesforce_oauth import get_salesforce_oauth
from services.databricks_client import get_databricks_client

# Base directory
BASE_DIR = Path(__file__).resolve().parent.parent

# Initialize FastAPI app
app = FastAPI(
    title="Account Consumption Dashboard API",
    description="Real-time DBU consumption & pipeline metrics for key accounts",
    version="1.0.0"
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount frontend static files
frontend_path = BASE_DIR / "frontend"
if frontend_path.exists():
    app.mount("/static", StaticFiles(directory=str(frontend_path)), name="static")

# Key accounts to track (names must match Salesforce exactly)
KEY_ACCOUNTS = [
    {"id": "capitalone", "name": "Capital One Financial", "display_name": "Capital One"},
    {"id": "citi", "name": "Citigroup", "display_name": "Citi"},
    {"id": "bofa", "name": "Bank of America", "display_name": "Bank of America"},
    {"id": "wellsfargo", "name": "Wells Fargo", "display_name": "Wells Fargo"},
]

# Initialize services (lazy loading)
_services = None

def get_services():
    global _services
    if _services is None:
        _services = {
            "salesforce": SalesforceClient(),
            "gtmhub": GTMHubClient(),
            "ai_analyst": AIAnalyst(databricks_client=get_databricks_client())
        }
    return _services

# Request/Response Models
class MetricTrend(BaseModel):
    current: float
    previous: float
    change_percent: float
    trend: str  # "up", "down", "stable"

class AccountMetrics(BaseModel):
    account_id: str
    account_name: str
    dbu_consumption: MetricTrend
    pipeline_value: float
    active_use_cases: int
    products: List[Dict[str, Any]]
    last_updated: str

class DBUByUseCase(BaseModel):
    use_case: str
    current_week_dbu: float
    previous_week_dbu: float
    wow_change_percent: float

class ProductUsage(BaseModel):
    product: str
    current_month: float
    previous_month: float
    mom_change_percent: float
    trend: str

class PipelineAccount(BaseModel):
    account_name: str
    use_cases_count: int
    pipeline_value: float
    stage: str

class TargetProgress(BaseModel):
    target: float
    current: float
    percent_complete: float
    gap: float
    on_track: bool

class QuestionRequest(BaseModel):
    question: str

class QuestionResponse(BaseModel):
    question: str
    answer: str
    data_sources: List[str]
    charts: Optional[List[Dict]] = None

# Endpoints

@app.get("/")
async def root():
    """Serve the dashboard."""
    index_path = BASE_DIR / "frontend" / "index.html"
    if index_path.exists():
        return FileResponse(str(index_path))
    return {"message": "Account Consumption Dashboard API", "version": "1.0.0"}

# ============================================
# OAuth Endpoints
# ============================================

@app.get("/oauth/salesforce/status")
async def salesforce_oauth_status():
    """Get Salesforce OAuth status."""
    oauth = get_salesforce_oauth()
    return oauth.get_status()

@app.get("/oauth/salesforce/connect")
async def salesforce_oauth_connect():
    """Initiate Salesforce OAuth flow."""
    oauth = get_salesforce_oauth()
    
    if not oauth.is_configured:
        # Return setup instructions if OAuth not configured
        return HTMLResponse(content="""
        <html>
        <head><title>Salesforce OAuth Setup</title></head>
        <body style="font-family: -apple-system, sans-serif; max-width: 600px; margin: 50px auto; padding: 20px;">
            <h1>🔐 Salesforce OAuth Setup Required</h1>
            <p>To enable OAuth, you need to create a Connected App in Salesforce:</p>
            <ol>
                <li>Log into <a href="https://databricks.lightning.force.com" target="_blank">Salesforce</a></li>
                <li>Go to Setup → App Manager → New Connected App</li>
                <li>Enable OAuth Settings with callback URL: <code>http://localhost:8001/oauth/salesforce/callback</code></li>
                <li>Select scopes: <code>api</code> and <code>refresh_token</code></li>
                <li>Save and copy the Consumer Key and Secret</li>
                <li>Set environment variables:
                    <pre>SALESFORCE_CLIENT_ID=your_consumer_key
SALESFORCE_CLIENT_SECRET=your_consumer_secret</pre>
                </li>
                <li>Restart the dashboard</li>
            </ol>
            <p><a href="/">← Back to Dashboard</a></p>
        </body>
        </html>
        """, status_code=200)
    
    # Redirect to Salesforce authorization
    auth_url = oauth.get_authorization_url()
    return RedirectResponse(url=auth_url)

@app.get("/oauth/salesforce/callback")
async def salesforce_oauth_callback(code: str = None, state: str = None, error: str = None, error_description: str = None):
    """Handle Salesforce OAuth callback."""
    
    if error:
        return HTMLResponse(content=f"""
        <html>
        <head><title>OAuth Error</title></head>
        <body style="font-family: -apple-system, sans-serif; max-width: 600px; margin: 50px auto; padding: 20px;">
            <h1>❌ Authentication Failed</h1>
            <p><strong>Error:</strong> {error}</p>
            <p>{error_description or ''}</p>
            <p><a href="/">← Back to Dashboard</a></p>
        </body>
        </html>
        """, status_code=400)
    
    if not code or not state:
        return HTMLResponse(content="""
        <html>
        <head><title>OAuth Error</title></head>
        <body style="font-family: -apple-system, sans-serif; max-width: 600px; margin: 50px auto; padding: 20px;">
            <h1>❌ Missing Parameters</h1>
            <p>Authorization code or state is missing.</p>
            <p><a href="/">← Back to Dashboard</a></p>
        </body>
        </html>
        """, status_code=400)
    
    oauth = get_salesforce_oauth()
    result = await oauth.exchange_code_for_token(code, state)
    
    if result.get("success"):
        # Update the Salesforce client with new credentials
        services = get_services()
        services["salesforce"]._connected = True
        services["salesforce"].access_token = oauth.access_token
        services["salesforce"].instance_url = oauth.instance_url
        
        return HTMLResponse(content=f"""
        <html>
        <head>
            <title>Connected!</title>
            <script>
                // Close this window and refresh the dashboard
                setTimeout(function() {{
                    if (window.opener) {{
                        window.opener.location.reload();
                        window.close();
                    }} else {{
                        window.location.href = '/';
                    }}
                }}, 2000);
            </script>
        </head>
        <body style="font-family: -apple-system, sans-serif; max-width: 600px; margin: 50px auto; padding: 20px; text-align: center;">
            <h1>✅ Salesforce Connected!</h1>
            <p>Successfully connected to: <strong>{result.get('instance_url')}</strong></p>
            <p>Redirecting to dashboard...</p>
        </body>
        </html>
        """)
    else:
        return HTMLResponse(content=f"""
        <html>
        <head><title>OAuth Error</title></head>
        <body style="font-family: -apple-system, sans-serif; max-width: 600px; margin: 50px auto; padding: 20px;">
            <h1>❌ Token Exchange Failed</h1>
            <p>{result.get('error', 'Unknown error')}</p>
            <p><a href="/">← Back to Dashboard</a></p>
        </body>
        </html>
        """, status_code=400)

@app.get("/oauth/salesforce/disconnect")
async def salesforce_oauth_disconnect():
    """Disconnect Salesforce (clear tokens)."""
    oauth = get_salesforce_oauth()
    oauth.clear_tokens()
    return {"success": True, "message": "Salesforce disconnected"}

# ============================================
# GTMHub Connection
# ============================================

class GTMHubConnectRequest(BaseModel):
    token: str

@app.post("/api/gtmhub/connect")
async def connect_gtmhub(request: GTMHubConnectRequest):
    """Connect GTMHub with a Databricks token."""
    token = request.token.strip()
    
    if not token:
        return {"success": False, "error": "Token is required"}
    
    if not token.startswith("dapi"):
        return {"success": False, "error": "Invalid token format - should start with 'dapi'"}
    
    # Update the GTMHub client with the new token
    services = get_services()
    services["gtmhub"].api_token = token
    services["gtmhub"]._connected = True
    
    # Store in environment for persistence (in production, use secure storage)
    import os
    os.environ["GTMHUB_API_TOKEN"] = token
    os.environ["DATABRICKS_TOKEN"] = token
    
    logger.info("GTMHub connected with provided token")
    
    return {"success": True, "message": "GTMHub connected successfully"}

@app.get("/api/gtmhub/disconnect")
async def disconnect_gtmhub():
    """Disconnect GTMHub."""
    services = get_services()
    services["gtmhub"].api_token = ""
    services["gtmhub"]._connected = False
    return {"success": True, "message": "GTMHub disconnected"}

# ============================================
# Databricks Delta Tables Connection
# ============================================

class DatabricksConnectRequest(BaseModel):
    token: str
    workspace_url: Optional[str] = None
    table_name: Optional[str] = None

@app.post("/api/databricks/connect")
async def connect_databricks(request: DatabricksConnectRequest):
    """Connect to Databricks with a token."""
    token = request.token.strip()
    
    if not token:
        return {"success": False, "error": "Token is required"}
    
    if not token.startswith("dapi"):
        return {"success": False, "error": "Invalid token format - should start with 'dapi'"}
    
    # Update environment and client
    import os
    os.environ["DATABRICKS_TOKEN"] = token
    
    if request.workspace_url:
        os.environ["DATABRICKS_WORKSPACE_URL"] = request.workspace_url
    
    if request.table_name:
        os.environ["DATABRICKS_CONSUMPTION_TABLE"] = request.table_name
    
    # Reinitialize client
    db_client = get_databricks_client()
    db_client.token = token
    if request.workspace_url:
        db_client.workspace_url = request.workspace_url.rstrip('/')
    if request.table_name:
        db_client.consumption_table = request.table_name
    
    # Test connection by discovering warehouse
    warehouse = await db_client._discover_warehouse()
    
    if warehouse:
        db_client._connected = True
        logger.info(f"Databricks connected: warehouse {warehouse}")
        return {"success": True, "message": "Databricks connected", "warehouse_id": warehouse}
    else:
        return {"success": False, "error": "Could not find SQL warehouse"}

@app.get("/api/databricks/status")
async def databricks_status():
    """Get Databricks connection status."""
    db_client = get_databricks_client()
    return {
        "connected": db_client.is_connected(),
        "workspace_url": db_client.workspace_url,
        "table": db_client.consumption_table,
        "warehouse_id": db_client.warehouse_id
    }

@app.get("/api/databricks/discover")
async def discover_table_schema():
    """Discover the schema of the consumption table."""
    db_client = get_databricks_client()
    
    if not db_client.token:
        return {"error": "Databricks not connected"}
    
    columns = await db_client.discover_columns()
    return {
        "table": db_client.consumption_table,
        "columns": columns
    }

@app.get("/api/databricks/query")
async def run_custom_query(sql: str = Query(..., description="SQL query to execute")):
    """Run a custom SQL query (for exploration)."""
    db_client = get_databricks_client()
    
    if not db_client.token:
        return {"error": "Databricks not connected"}
    
    # Safety check - only allow SELECT
    if not sql.strip().upper().startswith("SELECT"):
        return {"error": "Only SELECT queries are allowed"}
    
    results = await db_client.execute_query(sql)
    return {
        "query": sql,
        "row_count": len(results),
        "results": results[:100]  # Limit to 100 rows
    }

@app.get("/api/databricks/consumption")
async def get_databricks_consumption():
    """Get consumption data from Databricks."""
    db_client = get_databricks_client()
    
    if not db_client.is_connected():
        return {"error": "Databricks not connected", "data": []}
    
    data = await db_client.get_consumption_by_account()
    return {"data": data}

@app.get("/api/databricks/owners")
async def get_account_owners():
    """Get account owners for the 4 key accounts."""
    db_client = get_databricks_client()
    
    if not db_client.is_connected():
        return {"error": "Databricks not connected", "data": []}
    
    data = await db_client.get_account_owners()
    return {"data": data}

@app.get("/api/databricks/users")
async def get_users_for_accounts():
    """Get users from c360 list associated with key accounts."""
    db_client = get_databricks_client()
    
    if not db_client.is_connected():
        return {"error": "Databricks not connected", "data": []}
    
    data = await db_client.get_users_for_accounts()
    return {"data": data}

@app.get("/api/databricks/quarterly-usecases")
async def get_quarterly_use_cases(fiscal_year: Optional[int] = Query(None)):
    """Get use cases by account broken down by fiscal quarters (Jan-Jan)."""
    db_client = get_databricks_client()
    
    try:
        data = await db_client.get_use_cases_by_quarter(fiscal_year)
        return {"data": data}
    except Exception as e:
        print(f"Error fetching quarterly data: {e}")
        return {"error": str(e), "data": []}

@app.get("/api/databricks/pipeline-by-stage")
async def get_pipeline_by_stage(fiscal_year: Optional[int] = Query(None)):
    """Get ALL use cases by stage across all 4 accounts by quarters."""
    db_client = get_databricks_client()
    
    try:
        data = await db_client.get_all_usecases_by_stage(fiscal_year)
        return {"data": data}
    except Exception as e:
        print(f"Error fetching pipeline data: {e}")
        return {"error": str(e), "data": []}

@app.get("/api/databricks/individual-usecases")
async def get_individual_usecases():
    """Get individual use cases with their estimated $DBU for verification."""
    db_client = get_databricks_client()
    
    try:
        data = await db_client.get_individual_usecases()
        return {"data": data}
    except Exception as e:
        print(f"Error fetching individual use cases: {e}")
        return {"error": str(e), "data": []}

@app.get("/api/databricks/consumption-forecast")
async def get_consumption_forecast():
    """
    Get current consumption (actuals) and forecasted consumption.
    
    Shows historical monthly consumption + 6-month forecast based on trends.
    NOT including new use cases - only existing/live consumption.
    """
    db_client = get_databricks_client()
    
    try:
        data = await db_client.get_consumption_and_forecast()
        return data
    except Exception as e:
        print(f"Error fetching consumption forecast: {e}")
        return {"error": str(e), "accounts": []}

# ============================================
# Health & Status Endpoints
# ============================================

@app.get("/api/health")
async def health_check():
    """Health check endpoint."""
    services = get_services()
    db_client = get_databricks_client()
    
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "services": {
            "salesforce": services["salesforce"].is_connected(),
            "gtmhub": services["gtmhub"].is_connected(),
            "databricks": db_client.is_connected()
        }
    }

@app.get("/api/accounts", response_model=List[AccountMetrics])
async def get_account_metrics(
    days: int = Query(default=30, description="Number of days to query"),
    start_date: Optional[str] = Query(default=None, description="Start date (YYYY-MM-DD)"),
    end_date: Optional[str] = Query(default=None, description="End date (YYYY-MM-DD)")
):
    """Get real-time metrics for all key accounts."""
    db_client = get_databricks_client()
    metrics = []
    
    # Try Databricks first (preferred data source)
    if db_client.token:
        try:
            db_data = await db_client.get_consumption_by_account(days=days, start_date=start_date, end_date=end_date)
            
            if db_data:
                logger.info(f"Got {len(db_data)} accounts from Databricks")
                
                for row in db_data:
                    account_name = row.get("account_name", "")
                    current = float(row.get("current_week", 0) or 0)
                    previous = float(row.get("previous_week", 0) or 0)
                    change = ((current - previous) / previous * 100) if previous > 0 else 0
                    
                    # Find matching account config
                    account_config = next(
                        (a for a in KEY_ACCOUNTS if a["name"] == account_name), 
                        {"id": account_name.lower().replace(" ", ""), "name": account_name, "display_name": account_name}
                    )
                    
                    display_name = account_config.get("display_name", account_config.get("name", account_name))
                    
                    metrics.append(AccountMetrics(
                        account_id=account_config.get("id", ""),
                        account_name=display_name,
                        dbu_consumption=MetricTrend(
                            current=current,
                            previous=previous,
                            change_percent=round(change, 1),
                            trend="up" if change > 2 else "down" if change < -2 else "stable"
                        ),
                        pipeline_value=0,  # Would come from Salesforce
                        active_use_cases=int(row.get("use_case_count", 0) or 0),
                        products=[{"name": "Owner", "dbu": row.get("owner_name", "Unknown")}],
                        last_updated=datetime.now().isoformat()
                    ))
                
                if metrics:
                    return metrics
                    
        except Exception as e:
            logger.error(f"Error fetching from Databricks: {e}")
    
    # Fall back to mock data
    for account in KEY_ACCOUNTS:
        metrics.append(_get_mock_account_metrics(account))
    
    return metrics

@app.get("/api/dbu-by-usecase", response_model=List[DBUByUseCase])
async def get_dbu_by_usecase():
    """Get week-over-week DBU changes by use case."""
    db_client = get_databricks_client()
    
    # Try Databricks first
    if db_client.token:
        try:
            db_data = await db_client.get_dbu_by_use_case()
            
            if db_data:
                results = []
                for row in db_data:
                    current = float(row.get("current_week_dbu", 0) or 0)
                    previous = float(row.get("previous_week_dbu", 0) or 0)
                    change = ((current - previous) / previous * 100) if previous > 0 else 0
                    
                    results.append(DBUByUseCase(
                        use_case=row.get("use_case", "Unknown"),
                        current_week_dbu=current,
                        previous_week_dbu=previous,
                        wow_change_percent=round(change, 1)
                    ))
                
                if results:
                    return results
                    
        except Exception as e:
            logger.error(f"Error fetching DBU by use case from Databricks: {e}")
    
    # Fall back to mock data
    return _get_mock_dbu_by_usecase()

@app.get("/api/product-usage", response_model=List[ProductUsage])
async def get_product_usage():
    """Get monthly product usage changes."""
    db_client = get_databricks_client()
    
    # Try Databricks first
    if db_client.token:
        try:
            db_data = await db_client.get_product_usage()
            
            if db_data:
                results = []
                for row in db_data:
                    current = float(row.get("current_month", 0) or 0)
                    previous = float(row.get("previous_month", 0) or 0)
                    change = ((current - previous) / previous * 100) if previous > 0 else 0
                    
                    results.append(ProductUsage(
                        product=row.get("product", "Unknown"),
                        current_month=current,
                        previous_month=previous,
                        mom_change_percent=round(change, 1),
                        trend="up" if current > previous else "down"
                    ))
                
                if results:
                    return results
                    
        except Exception as e:
            logger.error(f"Error fetching product usage from Databricks: {e}")
    
    # Fall back to mock data
    return _get_mock_product_usage()

@app.get("/api/pipeline-by-account", response_model=List[PipelineAccount])
async def get_pipeline_by_account():
    """Get accounts generating use cases in pipeline."""
    services = get_services()
    
    try:
        data = await services["salesforce"].get_pipeline_by_account()
        return data
    except Exception as e:
        logger.error(f"Error fetching pipeline: {e}")
        return _get_mock_pipeline()

@app.get("/api/target-progress", response_model=TargetProgress)
async def get_target_progress():
    """Get progress against target."""
    services = get_services()
    
    try:
        data = await services["gtmhub"].get_target_progress()
        return data
    except Exception as e:
        logger.error(f"Error fetching target progress: {e}")
        return _get_mock_target_progress()

@app.post("/api/ask", response_model=QuestionResponse)
async def ask_question(request: QuestionRequest):
    """Ask a question about the data using AI."""
    services = get_services()
    ai_analyst = services["ai_analyst"]
    
    try:
        # Gather current data context
        accounts = await get_account_metrics()
        dbu_data = await get_dbu_by_usecase()
        product_data = await get_product_usage()
        pipeline = await get_pipeline_by_account()
        target = await get_target_progress()
        
        # Convert to dicts (handle both Pydantic models and raw dicts)
        def to_dict(obj):
            if isinstance(obj, dict):
                return obj
            if hasattr(obj, 'model_dump'):
                return obj.model_dump()
            if hasattr(obj, '__dict__'):
                return dict(obj)
            return obj
        
        context = {
            "accounts": [to_dict(a) for a in accounts],
            "dbu_by_usecase": [to_dict(d) for d in dbu_data],
            "product_usage": [to_dict(p) for p in product_data],
            "pipeline": [to_dict(p) for p in pipeline],
            "target_progress": to_dict(target)
        }
        
        # Check if this is a deep reasoning question first
        deep_answer = await ai_analyst.answer_deep_reasoning_question(request.question)
        if deep_answer:
            return {
                "question": request.question,
                "answer": deep_answer,
                "data_sources": ["Databricks Use Case Data (Deep Analysis)", "demand_plan_next_steps"],
                "charts": None
            }
        
        # Try the standard answer
        response = await ai_analyst.answer_question(request.question, context)
        
        # Check if this needs an async Databricks query (product-specific questions)
        if response.get("needs_async") or response.get("answer") == "NEEDS_ASYNC_QUERY":
            # This is a product/SKU specific question - query Databricks directly
            answer = await ai_analyst.answer_product_question(request.question)
            response["answer"] = answer
            response["data_sources"] = ["Databricks Delta Tables (Live Query)"]
        
        return response
    except Exception as e:
        logger.error(f"Error answering question: {e}")
        return QuestionResponse(
            question=request.question,
            answer=f"I encountered an error analyzing the data: {str(e)}. Please try rephrasing your question.",
            data_sources=[]
        )

# Mock data functions (used when APIs are not connected)
def _get_mock_account_metrics(account: dict) -> AccountMetrics:
    """Generate realistic mock metrics for an account."""
    import random
    base_dbu = {"capitalone": 45000, "citi": 38000, "bofa": 52000, "wellsfargo": 41000}
    base = base_dbu.get(account["id"], 40000)
    current = base + random.randint(-5000, 8000)
    previous = base + random.randint(-5000, 3000)
    change = ((current - previous) / previous * 100) if previous > 0 else 0
    
    return AccountMetrics(
        account_id=account["id"],
        account_name=account["name"],
        dbu_consumption=MetricTrend(
            current=current,
            previous=previous,
            change_percent=round(change, 1),
            trend="up" if change > 2 else "down" if change < -2 else "stable"
        ),
        pipeline_value=random.randint(500000, 3000000),
        active_use_cases=random.randint(5, 25),
        products=[
            {"name": "Delta Lake", "dbu": random.randint(5000, 15000)},
            {"name": "ML Runtime", "dbu": random.randint(3000, 12000)},
            {"name": "SQL Warehouse", "dbu": random.randint(8000, 20000)},
            {"name": "Workflows", "dbu": random.randint(2000, 8000)},
        ],
        last_updated=datetime.now().isoformat()
    )

def _get_mock_dbu_by_usecase() -> List[DBUByUseCase]:
    """Generate mock DBU by use case data."""
    use_cases = [
        ("Data Engineering", 125000, 118000),
        ("ML/AI Training", 85000, 72000),
        ("BI & Analytics", 95000, 98000),
        ("Real-time Streaming", 45000, 38000),
        ("Data Science", 62000, 58000),
        ("ETL Modernization", 78000, 82000),
    ]
    
    return [
        DBUByUseCase(
            use_case=uc[0],
            current_week_dbu=uc[1],
            previous_week_dbu=uc[2],
            wow_change_percent=round((uc[1] - uc[2]) / uc[2] * 100, 1)
        )
        for uc in use_cases
    ]

def _get_mock_product_usage() -> List[ProductUsage]:
    """Generate mock product usage data."""
    products = [
        ("Delta Lake", 450000, 420000),
        ("Unity Catalog", 180000, 145000),
        ("ML Runtime", 320000, 310000),
        ("SQL Warehouse", 520000, 540000),
        ("Workflows", 210000, 195000),
        ("Model Serving", 95000, 78000),
    ]
    
    return [
        ProductUsage(
            product=p[0],
            current_month=p[1],
            previous_month=p[2],
            mom_change_percent=round((p[1] - p[2]) / p[2] * 100, 1),
            trend="up" if p[1] > p[2] else "down"
        )
        for p in products
    ]

def _get_mock_pipeline() -> List[PipelineAccount]:
    """Generate mock pipeline data."""
    return [
        PipelineAccount(account_name="Capital One Bank", use_cases_count=12, pipeline_value=2800000, stage="Negotiation"),
        PipelineAccount(account_name="Citi", use_cases_count=8, pipeline_value=1950000, stage="Proposal"),
        PipelineAccount(account_name="Bank of America", use_cases_count=15, pipeline_value=3200000, stage="Discovery"),
        PipelineAccount(account_name="Wells Fargo", use_cases_count=6, pipeline_value=1400000, stage="Qualification"),
    ]

def _get_mock_target_progress() -> TargetProgress:
    """Generate mock target progress."""
    target = 15000000
    current = 11250000
    return TargetProgress(
        target=target,
        current=current,
        percent_complete=round(current / target * 100, 1),
        gap=target - current,
        on_track=current / target > 0.7
    )


if __name__ == "__main__":
    port = int(os.getenv("PORT", 8001))
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=True)

