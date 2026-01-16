/**
 * Account Consumption Dashboard
 * Interactive Frontend Application
 */

// ============================================
// State Management
// ============================================

const state = {
    accounts: [],
    dbuByUsecase: [],
    productUsage: [],
    pipeline: [],
    targetProgress: {},
    quarterlyUseCases: [],
    pipelineByStage: [],
    individualUseCases: [],
    consumptionForecast: { accounts: [] },
    isLoading: false,
    lastUpdated: null,
    chatExpanded: true,
    dateRange: {
        days: 30,
        startDate: null,
        endDate: null
    },
    fiscalYear: 2026,  // FY 2026 = January 2025 - January 2026
    ucFilters: {
        account: 'all',
        stage: 'all'
    },
    // Auto-refresh settings
    autoRefresh: {
        enabled: true,
        intervalSeconds: 60,  // Refresh every 60 seconds
        intervalId: null,
        lastDataHash: null    // Track if data actually changed
    }
};

// Chart instances
const charts = {
    quarterlyUseCases: null,
    quarterlyDbu: null,
    pipelineStage: null,
    consumptionForecast: null
};

// ============================================
// API Client
// ============================================

const API = {
    baseUrl: '',
    
    async get(endpoint) {
        try {
            const response = await fetch(`${this.baseUrl}${endpoint}`);
            if (!response.ok) throw new Error(`HTTP ${response.status}`);
            return await response.json();
        } catch (error) {
            console.error(`API Error [${endpoint}]:`, error);
            throw error;
        }
    },
    
    async post(endpoint, data) {
        try {
            const response = await fetch(`${this.baseUrl}${endpoint}`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(data)
            });
            if (!response.ok) throw new Error(`HTTP ${response.status}`);
            return await response.json();
        } catch (error) {
            console.error(`API Error [${endpoint}]:`, error);
            throw error;
        }
    }
};

// ============================================
// Data Fetching
// ============================================

async function fetchAllData() {
    setLoading(true);
    
    try {
        // Build query params for date range
        let dateParams = `days=${state.dateRange.days}`;
        if (state.dateRange.startDate && state.dateRange.endDate) {
            dateParams = `start_date=${state.dateRange.startDate}&end_date=${state.dateRange.endDate}`;
        }
        
        const [accounts, dbuByUsecase, productUsage, pipeline, targetProgress, consumptionForecast] = await Promise.all([
            API.get(`/api/accounts?${dateParams}`),
            API.get('/api/dbu-by-usecase'),
            API.get('/api/product-usage'),
            API.get('/api/pipeline-by-account'),
            API.get('/api/target-progress'),
            API.get('/api/databricks/consumption-forecast')
        ]);
        
        state.accounts = accounts;
        state.dbuByUsecase = dbuByUsecase;
        state.productUsage = productUsage;
        state.pipeline = pipeline;
        state.targetProgress = targetProgress;
        state.consumptionForecast = consumptionForecast;
        state.lastUpdated = new Date();
        
        updateConnectionStatus(true);
        renderDashboard();
    } catch (error) {
        console.error('Failed to fetch data:', error);
        updateConnectionStatus(false);
    } finally {
        setLoading(false);
    }
}

// ============================================
// Rendering
// ============================================

function renderDashboard() {
    renderConsumptionForecastChart();
    renderConsumptionForecastCards();
    updateLastUpdated();
    updateDateRangeDisplay();
}

// Quarterly chart configuration
const QUARTERLY_CONFIG = {
    quarters: ['Q1', 'Q2', 'Q3', 'Q4'],
    accounts: ['Capital One Financial', 'Citigroup', 'Bank of America', 'Wells Fargo'],
    displayNames: {
        'Capital One Financial': 'Capital One',
        'Citigroup': 'Citi',
        'Bank of America': 'Bank of America',
        'Wells Fargo': 'Wells Fargo'
    },
    colors: ['#ff6b6b', '#4ecdc4', '#45b7d1', '#96ceb4']
};

function getQuarterlyData(account, quarter, field) {
    // FY 2026 = Calendar Year 2025 (fiscal year starts in January)
    const calendarYear = state.fiscalYear - 1;
    const match = state.quarterlyUseCases.find(
        d => d.account_name === account && 
             d.fiscal_quarter === quarter && 
             String(d.fiscal_year) === String(calendarYear)
    );
    if (!match) {
        return 0;
    }
    return field === 'dbu' ? parseFloat(match.total_dbu || 0) : parseInt(match.use_case_count || 0);
}

function renderQuarterlyUseCasesChart() {
    const ctx = document.getElementById('chart-quarterly-usecases');
    if (!ctx) return;
    
    const { quarters, accounts, displayNames, colors } = QUARTERLY_CONFIG;
    
    const datasets = accounts.map((account, idx) => ({
        label: displayNames[account],
        data: quarters.map(q => getQuarterlyData(account, q, 'usecases')),
        backgroundColor: colors[idx],
        borderRadius: 6,
        barPercentage: 0.7
    }));
    
    if (charts.quarterlyUseCases) {
        charts.quarterlyUseCases.destroy();
    }
    
    charts.quarterlyUseCases = new Chart(ctx, {
        type: 'bar',
        data: { labels: quarters, datasets },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { display: true, position: 'top', labels: { color: '#8b949e' } },
                tooltip: {
                    backgroundColor: '#21262d',
                    titleColor: '#f0f6fc',
                    bodyColor: '#8b949e',
                    callbacks: {
                        label: (ctx) => `${ctx.dataset.label}: ${ctx.raw} use cases`
                    }
                }
            },
            scales: {
                x: { grid: { display: false }, ticks: { color: '#8b949e' } },
                y: { 
                    grid: { color: '#21262d' }, 
                    ticks: { color: '#8b949e', stepSize: 1 },
                    title: { display: true, text: 'Use Cases', color: '#8b949e' }
                }
            }
        }
    });
}

function renderQuarterlyDbuChart() {
    const ctx = document.getElementById('chart-quarterly-dbu');
    if (!ctx) return;
    
    const { quarters, accounts, displayNames, colors } = QUARTERLY_CONFIG;
    
    const datasets = accounts.map((account, idx) => ({
        label: displayNames[account],
        data: quarters.map(q => getQuarterlyData(account, q, 'dbu')),
        backgroundColor: colors[idx],
        borderRadius: 6,
        barPercentage: 0.7
    }));
    
    if (charts.quarterlyDbu) {
        charts.quarterlyDbu.destroy();
    }
    
    charts.quarterlyDbu = new Chart(ctx, {
        type: 'bar',
        data: { labels: quarters, datasets },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { display: true, position: 'top', labels: { color: '#8b949e' } },
                tooltip: {
                    backgroundColor: '#21262d',
                    titleColor: '#f0f6fc',
                    bodyColor: '#8b949e',
                    callbacks: {
                        label: (ctx) => `${ctx.dataset.label}: ${formatCurrency(ctx.raw)}`
                    }
                }
            },
            scales: {
                x: { grid: { display: false }, ticks: { color: '#8b949e' } },
                y: { 
                    grid: { color: '#21262d' }, 
                    ticks: { color: '#8b949e', callback: (v) => formatCurrency(v) },
                    title: { display: true, text: '$DBU', color: '#8b949e' }
                }
            }
        }
    });
}

function renderQuarterlyTable() {
    const tbody = document.getElementById('quarterly-table-body');
    if (!tbody) return;
    
    const { quarters, accounts, displayNames } = QUARTERLY_CONFIG;
    
    tbody.innerHTML = accounts.map(account => {
        const cells = quarters.map(q => {
            // Each quarter's values are already quarterly (not monthly)
            const useCases = getQuarterlyData(account, q, 'usecases');
            const dbu = getQuarterlyData(account, q, 'dbu');
            return `<td><span class="uc-count">${useCases}</span></td><td><span class="dbu-small">${formatCurrency(dbu)}</span></td>`;
        }).join('');
        
        return `<tr><td><span class="account-name">${displayNames[account]}</span></td>${cells}</tr>`;
    }).join('');
}

function renderQuarterlyCharts() {
    console.log('Rendering quarterly charts for FY', state.fiscalYear, '(Calendar Year', state.fiscalYear - 1, ')');
    console.log('Data sample:', state.quarterlyUseCases.slice(0, 3));
    renderQuarterlyUseCasesChart();
    renderQuarterlyDbuChart();
    renderQuarterlyTable();
}

async function fetchQuarterlyData() {
    try {
        console.log(`Fetching quarterly data for FY${state.fiscalYear}...`);
        const response = await API.get(`/api/databricks/quarterly-usecases?fiscal_year=${state.fiscalYear}`);
        state.quarterlyUseCases = response.data || [];
        console.log(`Received ${state.quarterlyUseCases.length} quarterly records:`, state.quarterlyUseCases);
        renderQuarterlyCharts();
    } catch (error) {
        console.error('Failed to fetch quarterly data:', error);
    }
}

async function fetchPipelineByStage() {
    try {
        console.log(`Fetching pipeline by stage for FY${state.fiscalYear}...`);
        const response = await API.get(`/api/databricks/pipeline-by-stage?fiscal_year=${state.fiscalYear}`);
        state.pipelineByStage = response.data || [];
        console.log(`Received ${state.pipelineByStage.length} pipeline records`);
        renderPipelineStageChart();
        renderPipelineTable();
    } catch (error) {
        console.error('Failed to fetch pipeline data:', error);
    }
}

function renderPipelineTable() {
    const tbody = document.getElementById('pipeline-table-body');
    if (!tbody) return;
    
    // Excluding Live and Lost stages
    const stages = ['Validating', 'Scoping', 'Evaluating', 'Confirming', 'Onboarding'];
    const { accounts, displayNames } = QUARTERLY_CONFIG;
    
    // Find the latest quarter with data for the selected fiscal year
    // FY 2026 = Calendar Year 2025
    const calendarYear = state.fiscalYear - 1;
    const quartersWithData = ['Q4', 'Q3', 'Q2', 'Q1'];
    let latestQuarter = 'Q4';
    for (const q of quartersWithData) {
        const hasData = state.pipelineByStage.some(
            d => d.fiscal_quarter === q && String(d.fiscal_year) === String(calendarYear)
        );
        if (hasData) {
            latestQuarter = q;
            break;
        }
    }
    
    // Update table header to show which quarter
    const tableHeader = document.querySelector('#pipeline-table thead th:last-child');
    if (tableHeader) {
        tableHeader.textContent = `Total (${latestQuarter})`;
    }
    
    tbody.innerHTML = accounts.map(account => {
        let totalPipeline = 0;
        const cells = stages.map(stage => {
            // Use only the latest quarter's data (quarterly values, not summed)
            const dbu = getPipelineData(account, latestQuarter, stage, 'dbu');
            const ucCount = getPipelineData(account, latestQuarter, stage, 'count');
            totalPipeline += dbu;
            return `<td><span class="uc-count">${ucCount}</span><br><span class="dbu-small">${formatCurrency(dbu)}</span></td>`;
        }).join('');
        
        return `<tr>
            <td><span class="account-name">${displayNames[account]}</span></td>
            ${cells}
            <td><strong>${formatCurrency(totalPipeline)}</strong></td>
        </tr>`;
    }).join('');
}

async function fetchIndividualUseCases() {
    try {
        const response = await API.get('/api/databricks/individual-usecases');
        state.individualUseCases = response.data || [];
        console.log(`Loaded ${state.individualUseCases.length} individual use cases`);
        renderUseCasesTable();
    } catch (error) {
        console.error('Failed to fetch individual use cases:', error);
    }
}

function renderUseCasesTable() {
    const tbody = document.getElementById('usecases-table-body');
    const summary = document.getElementById('usecases-summary');
    if (!tbody) return;
    
    const { displayNames } = QUARTERLY_CONFIG;
    
    // Apply filters
    let filtered = state.individualUseCases;
    if (state.ucFilters.account !== 'all') {
        filtered = filtered.filter(uc => uc.account_name === state.ucFilters.account);
    }
    if (state.ucFilters.stage !== 'all') {
        filtered = filtered.filter(uc => uc.stage === state.ucFilters.stage);
    }
    
    // Calculate summary
    const totalUCs = filtered.length;
    const totalDBU = filtered.reduce((sum, uc) => sum + parseFloat(uc.est_quarterly_dbu || 0), 0);
    
    // Render table (limit to 100 rows for performance)
    const displayData = filtered.slice(0, 100);
    
    tbody.innerHTML = displayData.map(uc => {
        const accDisplay = displayNames[uc.account_name] || uc.account_name;
        const name = (uc.usecase_name || 'Unknown').substring(0, 50);
        const dbu = parseFloat(uc.est_quarterly_dbu || 0);
        const owner = (uc.usecase_owner || '-').substring(0, 20);
        const stageClass = uc.stage === 'Live' ? 'stage-live' : 
                          uc.stage === 'Lost' ? 'stage-lost' : '';
        
        return `<tr>
            <td>${accDisplay}</td>
            <td title="${uc.usecase_name}">${name}</td>
            <td><span class="stage-badge ${stageClass}">${uc.stage}</span></td>
            <td class="dbu-value">${formatCurrency(dbu)}</td>
            <td>${owner}</td>
        </tr>`;
    }).join('');
    
    // Render summary
    if (summary) {
        const showing = Math.min(displayData.length, 100);
        summary.innerHTML = `
            <div class="summary-stats">
                <span><strong>${totalUCs}</strong> use cases</span>
                <span>|</span>
                <span>Total Est. $DBU/Qtr: <strong>${formatCurrency(totalDBU)}</strong></span>
                ${totalUCs > 100 ? `<span>| Showing first 100</span>` : ''}
            </div>
        `;
    }
}

function getPipelineData(account, quarter, stage, field) {
    // FY 2026 = Calendar Year 2025 (fiscal year starts in January)
    const calendarYear = state.fiscalYear - 1;
    const match = state.pipelineByStage.find(
        d => d.account_name === account && 
             d.stage === stage && 
             d.fiscal_quarter === quarter &&
             String(d.fiscal_year) === String(calendarYear)
    );
    if (!match) return 0;
    if (field === 'dbu') return parseFloat(match.estimated_dbu || 0);
    return parseInt(match.use_case_count || 0);
}

function renderPipelineStageChart() {
    const ctx = document.getElementById('chart-pipeline-stage');
    if (!ctx) return;
    
    // Excluding Live and Lost stages
    const stages = ['Validating', 'Scoping', 'Evaluating', 'Confirming', 'Onboarding'];
    const stageColors = {
        'Validating': '#e74c3c',
        'Scoping': '#e67e22',
        'Evaluating': '#f1c40f',
        'Confirming': '#3498db',
        'Onboarding': '#9b59b6'
    };
    
    const { accounts, displayNames } = QUARTERLY_CONFIG;
    const quarters = ['Q1', 'Q2', 'Q3', 'Q4'];
    
    // Create labels: "Account - Quarter"
    const labels = [];
    accounts.forEach(acc => {
        quarters.forEach(q => {
            labels.push(`${displayNames[acc]} ${q}`);
        });
    });
    
    // Create datasets for each stage (using estimated $DBU)
    const datasets = stages.map(stage => {
        const data = [];
        accounts.forEach(acc => {
            quarters.forEach(q => {
                data.push(getPipelineData(acc, q, stage, 'dbu'));
            });
        });
        
        return {
            label: stage,
            data,
            backgroundColor: stageColors[stage],
            borderRadius: 4
        };
    });
    
    if (charts.pipelineStage) {
        charts.pipelineStage.destroy();
    }
    
    charts.pipelineStage = new Chart(ctx, {
        type: 'bar',
        data: { labels, datasets },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { 
                    display: true, 
                    position: 'top',
                    labels: { color: '#8b949e', boxWidth: 12 }
                },
                tooltip: {
                    backgroundColor: '#21262d',
                    titleColor: '#f0f6fc',
                    bodyColor: '#8b949e',
                    callbacks: {
                        label: (ctx) => `${ctx.dataset.label}: ${formatCurrency(ctx.raw)}`
                    }
                }
            },
            scales: {
                x: { 
                    stacked: true,
                    grid: { display: false }, 
                    ticks: { color: '#8b949e', font: { size: 10 }, maxRotation: 45 }
                },
                y: { 
                    stacked: true,
                    grid: { color: '#21262d' }, 
                    ticks: { color: '#8b949e', callback: (v) => formatCurrency(v) },
                    title: { display: true, text: 'Estimated $DBU', color: '#8b949e' }
                }
            }
        }
    });
}

function renderAccountsTable() {
    const tbody = document.getElementById('accounts-table-body');
    if (!tbody) return;
    
    tbody.innerHTML = state.accounts.map(account => {
        const dbu = account.dbu_consumption || {};
        const change = dbu.change_percent || 0;
        const trend = dbu.trend || 'stable';
        
        // Get owner from products array (where we stored it)
        const ownerProduct = (account.products || []).find(p => p.name === 'Owner');
        const owner = ownerProduct ? ownerProduct.dbu : 'Unknown';
        
        const changeClass = change > 0 ? 'positive' : change < 0 ? 'negative' : 'neutral';
        const trendIcon = trend === 'up' 
            ? '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2"><path d="M18 15l-6-6-6 6"/></svg>'
            : trend === 'down'
            ? '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2"><path d="M6 9l6 6 6-6"/></svg>'
            : '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2"><path d="M5 12h14"/></svg>';
        
        return `
            <tr>
                <td><span class="account-name">${account.account_name}</span></td>
                <td><span class="owner-name">${owner}</span></td>
                <td><span class="dbu-value">${formatCurrency(dbu.current || 0)}</span></td>
                <td><span class="dbu-value">${formatCurrency(dbu.previous || 0)}</span></td>
                <td>
                    <span class="change-badge ${changeClass}">
                        ${change >= 0 ? '+' : ''}${change}%
                    </span>
                </td>
                <td>${account.active_use_cases || 0}</td>
                <td>
                    <span class="trend-arrow ${trend}">
                        ${trendIcon}
                    </span>
                </td>
            </tr>
        `;
    }).join('');
}

// ============================================
// Consumption vs Forecast Chart
// ============================================

const ACCOUNT_COLORS = {
    'Capital One Financial': { actual: '#FF6B35', forecast: 'rgba(255, 107, 53, 0.4)', border: '#FF6B35' },
    'Citigroup': { actual: '#4ECDC4', forecast: 'rgba(78, 205, 196, 0.4)', border: '#4ECDC4' },
    'Bank of America': { actual: '#45B7D1', forecast: 'rgba(69, 183, 209, 0.4)', border: '#45B7D1' },
    'Wells Fargo': { actual: '#96CEB4', forecast: 'rgba(150, 206, 180, 0.4)', border: '#96CEB4' }
};

const ACCOUNT_DISPLAY_NAMES = {
    'Capital One Financial': 'Capital One',
    'Citigroup': 'Citi',
    'Bank of America': 'Bank of America',
    'Wells Fargo': 'Wells Fargo'
};

function renderConsumptionForecastChart() {
    const ctx = document.getElementById('chart-consumption-forecast');
    if (!ctx) return;
    
    const forecastData = state.consumptionForecast?.accounts || [];
    if (forecastData.length === 0) return;
    
    // Destroy existing chart
    if (charts.consumptionForecast) {
        charts.consumptionForecast.destroy();
    }
    
    // Collect all months for x-axis (actuals + forecast)
    const allMonths = new Set();
    forecastData.forEach(acc => {
        (acc.actuals || []).forEach(a => allMonths.add(a.month.slice(0, 7)));
        (acc.forecast || []).forEach(f => allMonths.add(f.month.slice(0, 7)));
    });
    
    const sortedMonths = Array.from(allMonths).sort();
    const labels = sortedMonths.map(m => {
        const [year, month] = m.split('-');
        const monthNames = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
        return `${monthNames[parseInt(month) - 1]} ${year.slice(2)}`;
    });
    
    // Find the dividing line between actuals and forecast
    const currentMonth = new Date().toISOString().slice(0, 7);
    const forecastStartIndex = sortedMonths.findIndex(m => m > currentMonth);
    
    // Build datasets for each account
    const datasets = [];
    
    forecastData.forEach(acc => {
        const colors = ACCOUNT_COLORS[acc.account_name] || { 
            actual: '#888', forecast: 'rgba(136, 136, 136, 0.4)', border: '#888' 
        };
        const displayName = ACCOUNT_DISPLAY_NAMES[acc.account_name] || acc.account_name;
        
        // Create data arrays
        const actualsData = new Array(sortedMonths.length).fill(null);
        const forecastDataArr = new Array(sortedMonths.length).fill(null);
        
        (acc.actuals || []).forEach(a => {
            const idx = sortedMonths.indexOf(a.month.slice(0, 7));
            if (idx !== -1) actualsData[idx] = a.dbu;
        });
        
        (acc.forecast || []).forEach(f => {
            const idx = sortedMonths.indexOf(f.month.slice(0, 7));
            if (idx !== -1) forecastDataArr[idx] = f.dbu;
        });
        
        // Actuals line (solid)
        datasets.push({
            label: `${displayName} (Actual)`,
            data: actualsData,
            borderColor: colors.actual,
            backgroundColor: colors.actual,
            borderWidth: 2,
            fill: false,
            tension: 0.3,
            pointRadius: 3,
            pointHoverRadius: 6,
            spanGaps: true
        });
        
        // Forecast line (dashed)
        datasets.push({
            label: `${displayName} (Forecast)`,
            data: forecastDataArr,
            borderColor: colors.forecast,
            backgroundColor: colors.forecast,
            borderWidth: 2,
            borderDash: [5, 5],
            fill: false,
            tension: 0.3,
            pointRadius: 3,
            pointStyle: 'triangle',
            pointHoverRadius: 6,
            spanGaps: true
        });
    });
    
    charts.consumptionForecast = new Chart(ctx, {
        type: 'line',
        data: { labels, datasets },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            interaction: {
                mode: 'index',
                intersect: false
            },
            plugins: {
                legend: {
                    position: 'top',
                    labels: {
                        usePointStyle: true,
                        padding: 15,
                        font: { family: 'DM Sans', size: 11 }
                    }
                },
                tooltip: {
                    backgroundColor: 'rgba(15, 23, 42, 0.95)',
                    titleFont: { family: 'DM Sans', weight: '600' },
                    bodyFont: { family: 'DM Sans' },
                    padding: 12,
                    callbacks: {
                        label: function(context) {
                            const value = context.parsed.y;
                            if (value === null) return null;
                            return `${context.dataset.label}: ${formatCurrency(value)}`;
                        }
                    }
                },
                annotation: forecastStartIndex > 0 ? {
                    annotations: {
                        forecastLine: {
                            type: 'line',
                            xMin: forecastStartIndex - 0.5,
                            xMax: forecastStartIndex - 0.5,
                            borderColor: 'rgba(255, 255, 255, 0.3)',
                            borderWidth: 2,
                            borderDash: [5, 5],
                            label: {
                                display: true,
                                content: 'Forecast →',
                                position: 'start',
                                font: { size: 10 },
                                color: 'rgba(255, 255, 255, 0.6)'
                            }
                        }
                    }
                } : {}
            },
            scales: {
                y: {
                    beginAtZero: true,
                    grid: { color: 'rgba(255, 255, 255, 0.06)' },
                    ticks: {
                        color: 'rgba(255, 255, 255, 0.6)',
                        font: { family: 'JetBrains Mono', size: 10 },
                        callback: value => formatCurrency(value)
                    }
                },
                x: {
                    grid: { display: false },
                    ticks: {
                        color: 'rgba(255, 255, 255, 0.6)',
                        font: { family: 'DM Sans', size: 10 },
                        maxRotation: 45,
                        minRotation: 45
                    }
                }
            }
        }
    });
}

function renderConsumptionForecastCards() {
    const container = document.getElementById('consumption-forecast-cards');
    if (!container) return;
    
    const forecastData = state.consumptionForecast?.accounts || [];
    if (forecastData.length === 0) {
        container.innerHTML = '';
        return;
    }
    
    const cards = forecastData.map(acc => {
        const displayName = ACCOUNT_DISPLAY_NAMES[acc.account_name] || acc.account_name;
        const colors = ACCOUNT_COLORS[acc.account_name] || { actual: '#888' };
        
        // Get last 3 months of actuals for current run rate
        const recentActuals = (acc.actuals || []).slice(-3);
        const currentRunRate = recentActuals.length > 0 
            ? recentActuals.reduce((sum, a) => sum + a.dbu, 0) / recentActuals.length 
            : 0;
        
        // Get 6-month forecast total
        const forecastTotal = (acc.forecast || []).reduce((sum, f) => sum + f.dbu, 0);
        const avgForecast = forecastTotal / Math.max((acc.forecast || []).length, 1);
        
        // Calculate projected growth
        const projectedGrowth = currentRunRate > 0 
            ? ((avgForecast - currentRunRate) / currentRunRate * 100).toFixed(1) 
            : 0;
        
        const growthClass = projectedGrowth > 0 ? 'positive' : projectedGrowth < 0 ? 'negative' : 'neutral';
        const growthIcon = projectedGrowth > 0 ? '↑' : projectedGrowth < 0 ? '↓' : '→';
        
        return `
            <div class="forecast-card" style="border-left: 4px solid ${colors.actual}">
                <div class="forecast-card-header">
                    <h4>${displayName}</h4>
                    <span class="growth-badge ${growthClass}">${growthIcon} ${Math.abs(projectedGrowth)}%</span>
                </div>
                <div class="forecast-card-metrics">
                    <div class="metric">
                        <span class="metric-label">Current Monthly</span>
                        <span class="metric-value">${formatCurrency(currentRunRate)}</span>
                    </div>
                    <div class="metric">
                        <span class="metric-label">Avg Forecast</span>
                        <span class="metric-value">${formatCurrency(avgForecast)}</span>
                    </div>
                    <div class="metric">
                        <span class="metric-label">6-Mo Projection</span>
                        <span class="metric-value">${formatCurrency(forecastTotal)}</span>
                    </div>
                </div>
            </div>
        `;
    }).join('');
    
    container.innerHTML = cards;
}

// ============================================
// AI Chat
// ============================================

async function sendChatMessage(message) {
    if (!message.trim()) return;
    
    const messagesContainer = document.getElementById('chat-messages');
    const input = document.getElementById('chat-input');
    
    // Add user message
    messagesContainer.innerHTML += `
        <div class="chat-message user">
            <div class="message-content">${escapeHtml(message)}</div>
        </div>
    `;
    
    // Add loading indicator
    const loadingId = 'loading-' + Date.now();
    messagesContainer.innerHTML += `
        <div class="chat-message ai" id="${loadingId}">
            <div class="message-content">
                <div class="loading">
                    <span></span><span></span><span></span>
                </div>
            </div>
        </div>
    `;
    
    // Scroll to bottom
    messagesContainer.scrollTop = messagesContainer.scrollHeight;
    input.value = '';
    
    try {
        const response = await API.post('/api/ask', { question: message });
        
        // Remove loading and add response
        document.getElementById(loadingId).remove();
        
        // Format the answer (convert markdown-like formatting)
        const formattedAnswer = formatAIResponse(response.answer);
        
        messagesContainer.innerHTML += `
            <div class="chat-message ai">
                <div class="message-content">${formattedAnswer}</div>
            </div>
        `;
    } catch (error) {
        document.getElementById(loadingId).remove();
        messagesContainer.innerHTML += `
            <div class="chat-message ai">
                <div class="message-content">
                    Sorry, I encountered an error processing your question. Please try again.
                </div>
            </div>
        `;
    }
    
    messagesContainer.scrollTop = messagesContainer.scrollHeight;
}

function formatAIResponse(text) {
    if (!text) return '';
    
    // Convert markdown-style formatting
    return text
        .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
        .replace(/\n/g, '<br>')
        .replace(/- /g, '• ');
}

function toggleChat() {
    const body = document.getElementById('chat-body');
    const toggle = document.getElementById('chat-toggle');
    
    state.chatExpanded = !state.chatExpanded;
    
    if (state.chatExpanded) {
        body.classList.remove('collapsed');
        toggle.classList.remove('collapsed');
    } else {
        body.classList.add('collapsed');
        toggle.classList.add('collapsed');
    }
}

// ============================================
// Utilities
// ============================================

function formatNumber(num) {
    if (num >= 1000000) {
        return (num / 1000000).toFixed(1) + 'M';
    } else if (num >= 1000) {
        return (num / 1000).toFixed(0) + 'K';
    }
    return num.toLocaleString();
}

function formatCurrency(num) {
    if (num >= 1000000) {
        return '$' + (num / 1000000).toFixed(2) + 'M';
    } else if (num >= 1000) {
        return '$' + (num / 1000).toFixed(1) + 'K';
    }
    return '$' + num.toLocaleString(undefined, { minimumFractionDigits: 0, maximumFractionDigits: 0 });
}

function updateDateRangeDisplay() {
    const subtitle = document.getElementById('table-date-range');
    if (subtitle) {
        if (state.dateRange.startDate && state.dateRange.endDate) {
            subtitle.textContent = `${state.dateRange.startDate} to ${state.dateRange.endDate}`;
        } else {
            subtitle.textContent = `Last ${state.dateRange.days} days`;
        }
    }
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

function setLoading(loading) {
    state.isLoading = loading;
    const btn = document.getElementById('refresh-btn');
    if (btn) {
        btn.disabled = loading;
        btn.style.opacity = loading ? '0.5' : '1';
    }
}

function updateConnectionStatus(connected) {
    const status = document.getElementById('connection-status');
    if (status) {
        const dot = status.querySelector('.status-dot');
        const text = status.querySelector('span:last-child');
        
        if (connected) {
            dot.classList.add('connected');
            text.textContent = 'Connected';
        } else {
            dot.classList.remove('connected');
            text.textContent = 'Using cached data';
        }
    }
}

function updateLastUpdated() {
    const el = document.getElementById('last-updated');
    if (el && state.lastUpdated) {
        el.textContent = `Last updated: ${state.lastUpdated.toLocaleTimeString()}`;
    }
}

// ============================================
// Navigation
// ============================================

function setupNavigation() {
    document.querySelectorAll('.nav-item').forEach(item => {
        item.addEventListener('click', (e) => {
            e.preventDefault();
            
            // Update active state
            document.querySelectorAll('.nav-item').forEach(i => i.classList.remove('active'));
            item.classList.add('active');
            
            // Update page title
            const view = item.dataset.view;
            const titles = {
                dashboard: 'Dashboard',
                accounts: 'Key Accounts',
                usecases: 'DBU by Use Case',
                products: 'Product Usage',
                pipeline: 'Pipeline',
                target: 'Quota Tracking'
            };
            
            document.getElementById('page-title').textContent = titles[view] || 'Dashboard';
        });
    });
}

// ============================================
// Event Listeners
// ============================================

function setupEventListeners() {
    // Refresh button
    document.getElementById('refresh-btn')?.addEventListener('click', fetchAllData);
    
    // Date range picker
    const dateRangeSelect = document.getElementById('date-range-select');
    const customDates = document.getElementById('custom-dates');
    const applyDatesBtn = document.getElementById('apply-dates-btn');
    
    dateRangeSelect?.addEventListener('change', (e) => {
        if (e.target.value === 'custom') {
            customDates.style.display = 'flex';
        } else {
            customDates.style.display = 'none';
            state.dateRange.days = parseInt(e.target.value);
            state.dateRange.startDate = null;
            state.dateRange.endDate = null;
        }
    });
    
    applyDatesBtn?.addEventListener('click', () => {
        const select = document.getElementById('date-range-select');
        if (select.value === 'custom') {
            state.dateRange.startDate = document.getElementById('start-date').value;
            state.dateRange.endDate = document.getElementById('end-date').value;
        } else {
            state.dateRange.days = parseInt(select.value);
        }
        fetchAllData();
    });
    
    // Chat toggle
    document.getElementById('chat-toggle')?.addEventListener('click', toggleChat);
    document.querySelector('.ai-chat-header')?.addEventListener('click', (e) => {
        if (e.target.closest('.chat-toggle')) return;
        toggleChat();
    });
    
    // Chat input
    const chatInput = document.getElementById('chat-input');
    const chatSend = document.getElementById('chat-send');
    
    chatInput?.addEventListener('keypress', (e) => {
        if (e.key === 'Enter') {
            sendChatMessage(chatInput.value);
        }
    });
    
    chatSend?.addEventListener('click', () => {
        sendChatMessage(chatInput.value);
    });
}

// ============================================
// OAuth & Connections
// ============================================

async function checkConnectionStatus() {
    try {
        // Check Salesforce status
        const sfStatus = await API.get('/oauth/salesforce/status');
        updateSalesforceStatus(sfStatus);
        
        // Check overall health
        const health = await API.get('/api/health');
        updateGTMHubStatus(health.services?.gtmhub || false);
        
    } catch (error) {
        console.error('Error checking connection status:', error);
    }
}

function updateSalesforceStatus(status) {
    const badge = document.getElementById('sf-status');
    const btn = document.getElementById('sf-connect-btn');
    
    if (status.authenticated) {
        badge.textContent = 'Connected';
        badge.className = 'status-badge connected';
        btn.textContent = 'Disconnect';
        btn.className = 'connect-btn connected';
        btn.onclick = disconnectSalesforce;
    } else if (status.configured) {
        badge.textContent = 'Not Connected';
        badge.className = 'status-badge disconnected';
        btn.textContent = 'Connect';
        btn.className = 'connect-btn';
        btn.onclick = connectSalesforce;
    } else {
        badge.textContent = 'Setup Required';
        badge.className = 'status-badge disconnected';
        btn.textContent = 'Setup';
        btn.className = 'connect-btn';
        btn.onclick = connectSalesforce;
    }
}

function updateGTMHubStatus(connected) {
    const badge = document.getElementById('gtm-status');
    const btn = document.getElementById('gtm-connect-btn');
    
    if (connected) {
        badge.textContent = 'Connected';
        badge.className = 'status-badge connected';
        btn.textContent = 'Connected';
        btn.className = 'connect-btn connected';
    } else {
        badge.textContent = 'Not Connected';
        badge.className = 'status-badge disconnected';
        btn.textContent = 'Connect';
        btn.className = 'connect-btn';
    }
}

function connectSalesforce() {
    // Open OAuth flow in a popup
    const width = 600;
    const height = 700;
    const left = (window.screen.width - width) / 2;
    const top = (window.screen.height - height) / 2;
    
    const popup = window.open(
        '/oauth/salesforce/connect',
        'Salesforce Login',
        `width=${width},height=${height},left=${left},top=${top}`
    );
    
    // Check for popup close and refresh status
    const checkClosed = setInterval(() => {
        if (popup.closed) {
            clearInterval(checkClosed);
            checkConnectionStatus();
            fetchAllData();
        }
    }, 1000);
}

async function disconnectSalesforce() {
    try {
        await API.get('/oauth/salesforce/disconnect');
        checkConnectionStatus();
    } catch (error) {
        console.error('Error disconnecting Salesforce:', error);
    }
}

function showGTMModal() {
    document.getElementById('gtm-modal').style.display = 'flex';
    document.getElementById('databricks-token').focus();
}

function closeGTMModal() {
    document.getElementById('gtm-modal').style.display = 'none';
    document.getElementById('databricks-token').value = '';
}

async function connectGTMHub() {
    const token = document.getElementById('databricks-token').value.trim();
    
    if (!token) {
        alert('Please enter a Databricks token');
        return;
    }
    
    if (!token.startsWith('dapi')) {
        alert('Databricks tokens should start with "dapi"');
        return;
    }
    
    try {
        const response = await API.post('/api/gtmhub/connect', { token });
        
        if (response.success) {
            closeGTMModal();
            checkConnectionStatus();
            fetchAllData();
            alert('✅ GTMHub connected successfully!');
        } else {
            alert('❌ Connection failed: ' + (response.error || 'Unknown error'));
        }
    } catch (error) {
        console.error('Error connecting GTMHub:', error);
        alert('❌ Connection failed. Please check your token.');
    }
}

// Close modal on Escape key
document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
        closeGTMModal();
    }
});

// Close modal on overlay click
document.addEventListener('click', (e) => {
    if (e.target.classList.contains('modal-overlay')) {
        closeGTMModal();
    }
});

// ============================================
// Initialize
// ============================================

document.addEventListener('DOMContentLoaded', () => {
    setupNavigation();
    setupEventListeners();
    checkConnectionStatus();
    fetchAllData();
    fetchQuarterlyData();
    fetchPipelineByStage();
    fetchIndividualUseCases();
    
    // Fiscal year selector
    const fiscalYearSelect = document.getElementById('fiscal-year');
    if (fiscalYearSelect) {
        fiscalYearSelect.addEventListener('change', (e) => {
            state.fiscalYear = parseInt(e.target.value);
            fetchQuarterlyData();
            fetchPipelineByStage();
        });
    }
    
    // Use case filters
    const accountFilter = document.getElementById('uc-account-filter');
    const stageFilter = document.getElementById('uc-stage-filter');
    
    if (accountFilter) {
        accountFilter.addEventListener('change', (e) => {
            state.ucFilters.account = e.target.value;
            renderUseCasesTable();
        });
    }
    
    if (stageFilter) {
        stageFilter.addEventListener('change', (e) => {
            state.ucFilters.stage = e.target.value;
            renderUseCasesTable();
        });
    }
    
    // Initialize auto-refresh
    initAutoRefresh();
    
    // Check connection status every minute
    setInterval(checkConnectionStatus, 60 * 1000);
    
    // Refresh when tab becomes visible (user returns to tab)
    document.addEventListener('visibilitychange', () => {
        if (document.visibilityState === 'visible' && state.autoRefresh.enabled) {
            // Only refresh if it's been more than 30 seconds since last update
            const timeSinceUpdate = Date.now() - (state.lastUpdated?.getTime() || 0);
            if (timeSinceUpdate > 30000) {
                console.log('Tab visible - refreshing data...');
                refreshAllData();
            }
        }
    });
    
    // Auto-refresh toggle listener
    const autoRefreshToggle = document.getElementById('auto-refresh-toggle');
    if (autoRefreshToggle) {
        autoRefreshToggle.addEventListener('change', (e) => {
            toggleAutoRefresh(e.target.checked);
        });
    }
    
    // Refresh interval selector listener
    const refreshIntervalSelect = document.getElementById('refresh-interval');
    if (refreshIntervalSelect) {
        refreshIntervalSelect.addEventListener('change', (e) => {
            setRefreshInterval(parseInt(e.target.value));
        });
    }
});

// ============================================
// Auto-Refresh System
// ============================================

function initAutoRefresh() {
    if (state.autoRefresh.enabled) {
        startAutoRefresh();
    }
    updateAutoRefreshUI();
}

function startAutoRefresh() {
    // Clear any existing interval
    if (state.autoRefresh.intervalId) {
        clearInterval(state.autoRefresh.intervalId);
    }
    
    // Set up new interval
    state.autoRefresh.intervalId = setInterval(() => {
        if (!state.isLoading) {
            console.log(`Auto-refresh triggered (every ${state.autoRefresh.intervalSeconds}s)`);
            refreshAllData();
        }
    }, state.autoRefresh.intervalSeconds * 1000);
    
    state.autoRefresh.enabled = true;
    updateAutoRefreshUI();
}

function stopAutoRefresh() {
    if (state.autoRefresh.intervalId) {
        clearInterval(state.autoRefresh.intervalId);
        state.autoRefresh.intervalId = null;
    }
    state.autoRefresh.enabled = false;
    updateAutoRefreshUI();
}

function toggleAutoRefresh(enabled) {
    if (enabled) {
        startAutoRefresh();
    } else {
        stopAutoRefresh();
    }
}

function setRefreshInterval(seconds) {
    state.autoRefresh.intervalSeconds = seconds;
    if (state.autoRefresh.enabled) {
        startAutoRefresh(); // Restart with new interval
    }
}

function updateAutoRefreshUI() {
    const toggle = document.getElementById('auto-refresh-toggle');
    const indicator = document.getElementById('auto-refresh-indicator');
    const intervalSelect = document.getElementById('refresh-interval');
    
    if (toggle) {
        toggle.checked = state.autoRefresh.enabled;
    }
    
    if (indicator) {
        indicator.className = `auto-refresh-indicator ${state.autoRefresh.enabled ? 'active' : 'paused'}`;
        indicator.title = state.autoRefresh.enabled 
            ? `Auto-refresh every ${state.autoRefresh.intervalSeconds}s` 
            : 'Auto-refresh paused';
    }
    
    if (intervalSelect) {
        intervalSelect.value = state.autoRefresh.intervalSeconds;
    }
}

async function refreshAllData() {
    // Refresh all data sources
    await Promise.all([
        fetchAllData(),
        fetchQuarterlyData(),
        fetchPipelineByStage(),
        fetchIndividualUseCases()
    ]);
    
    // Show refresh indicator
    showRefreshIndicator();
}

function showRefreshIndicator() {
    const indicator = document.getElementById('refresh-flash');
    if (indicator) {
        indicator.classList.add('flash');
        setTimeout(() => indicator.classList.remove('flash'), 1000);
    }
}

