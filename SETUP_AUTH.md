# Authentication Setup Guide

This guide walks you through connecting the Account Consumption Dashboard to your Salesforce and GTMHub instances.

---

## 🔐 Option 1: Salesforce OAuth Setup

### Step 1: Create a Connected App in Salesforce

1. **Log into Salesforce**: https://databricks.lightning.force.com

2. **Navigate to Setup**:
   - Click the gear icon (⚙️) → **Setup**
   - In Quick Find, search for **"App Manager"**

3. **Create New Connected App**:
   - Click **"New Connected App"**
   - Fill in the required fields:
     - **Connected App Name**: `Account Consumption Dashboard`
     - **API Name**: `Account_Consumption_Dashboard`
     - **Contact Email**: Your email

4. **Enable OAuth Settings**:
   - Check **"Enable OAuth Settings"**
   - **Callback URL**: `http://localhost:8001/oauth/callback`
   - **Selected OAuth Scopes**:
     - `Access and manage your data (api)`
     - `Perform requests on your behalf at any time (refresh_token, offline_access)`
   - Click **Save**

5. **Get Your Credentials**:
   - After saving, click **"Manage Consumer Details"**
   - Copy the **Consumer Key** (Client ID)
   - Copy the **Consumer Secret** (Client Secret)

6. **Get Your Security Token** (if using password flow):
   - Go to your personal settings → **Reset My Security Token**
   - Check your email for the token

### Step 2: Add Credentials to .env

```bash
SALESFORCE_URL=https://databricks.lightning.force.com
SALESFORCE_CLIENT_ID=your_consumer_key_here
SALESFORCE_CLIENT_SECRET=your_consumer_secret_here
SALESFORCE_USERNAME=your.email@databricks.com
SALESFORCE_PASSWORD=your_password
SALESFORCE_SECURITY_TOKEN=your_security_token
```

---

## 🔐 Option 2: Quick Salesforce Session Token (Development)

If you just want to test quickly without setting up OAuth:

1. **Log into Salesforce** in your browser
2. **Open Developer Console**: Click the gear → **Developer Console**
3. **Get Session ID**:
   - In Developer Console, go to **Debug** → **Open Execute Anonymous Window**
   - Run: `System.debug(UserInfo.getSessionId());`
   - Check the logs for the session ID

4. **Add to .env**:
```bash
SALESFORCE_ACCESS_TOKEN=your_session_id_here
SALESFORCE_INSTANCE_URL=https://databricks.my.salesforce.com
```

> ⚠️ Note: Session tokens expire after a few hours.

---

## 🔐 GTMHub / Databricks App Authentication

The GTM Analytics app is a Databricks App, so it uses Databricks authentication.

### Option A: Personal Access Token (Recommended)

1. **Log into the Databricks Workspace** associated with the app:
   - The app URL suggests Azure Databricks
   - Go to your Azure Databricks workspace

2. **Generate a Personal Access Token**:
   - Click your username in the top-right → **User Settings**
   - Go to **Access Tokens** tab
   - Click **Generate New Token**
   - Give it a name like `consumption-dashboard`
   - Set expiration (or no expiration for dev)
   - **Copy the token immediately** (you won't see it again!)

3. **Add to .env**:
```bash
GTMHUB_URL=https://gtm-analytics-2548836972759138.18.azure.databricksapps.com
DATABRICKS_TOKEN=dapi_your_token_here
```

### Option B: OAuth with Databricks

If the GTM Analytics app requires OAuth:

1. The app should prompt you to authenticate when you visit it
2. After authenticating, the dashboard can use the same session

---

## 🧪 Testing Your Configuration

After adding credentials, restart the dashboard:

```bash
# Kill existing server
pkill -f "python3 main.py"

# Start fresh
cd ~/Documents/Cursor-firstproject/account-consumption-dashboard/backend
python3 main.py
```

Then check the health endpoint:
```bash
curl http://localhost:8001/api/health
```

You should see:
```json
{
  "status": "healthy",
  "services": {
    "salesforce": true,  // Should be true now
    "gtmhub": true       // Should be true now
  }
}
```

---

## 🔍 Troubleshooting

### Salesforce "Invalid Grant" Error
- Check that your password + security token are correct
- Ensure the Connected App is activated
- Verify your IP is whitelisted (Setup → Network Access)

### GTMHub 401 Unauthorized
- Token may have expired - generate a new one
- Check that the token has access to the app's workspace

### CORS Errors
- The backend handles CORS, but your browser may cache old responses
- Try incognito mode or clear cache

---

## 📧 Need Help?

If you encounter issues with:
- **Salesforce OAuth**: Contact your Salesforce admin for Connected App approval
- **Databricks Token**: Check with your workspace admin for token permissions

