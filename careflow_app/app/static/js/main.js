// CareFlow AI - Main JavaScript
// Vanilla JS for interactive components

(function() {
    'use strict';
    
    // Global state
    window.CareFlow = {
        apiBase: '/api',
        csrfToken: null,
        refreshIntervals: {}
    };
    
    // Utility Functions
    const Utils = {
        // API helper
        async api(endpoint, options = {}) {
            const defaultOptions = {
                headers: {
                    'Content-Type': 'application/json',
                    'X-Requested-With': 'XMLHttpRequest'
                },
                credentials: 'same-origin'
            };
            
            const response = await fetch(`${CareFlow.apiBase}${endpoint}`, {
                ...defaultOptions,
                ...options,
                headers: { ...defaultOptions.headers, ...options.headers }
            });
            
            if (!response.ok) {
                const error = await response.json().catch(() => ({ error: 'Request failed' }));
                throw new Error(error.error || `HTTP ${response.status}`);
            }
            
            return response.json();
        },
        
        // Format date
        formatDate(dateStr, options = {}) {
            if (!dateStr) return '-';
            const date = new Date(dateStr);
            return date.toLocaleDateString('en-IN', {
                year: 'numeric',
                month: 'short',
                day: 'numeric',
                ...options
            });
        },
        
        formatDateTime(dateStr) {
            if (!dateStr) return '-';
            const date = new Date(dateStr);
            return date.toLocaleString('en-IN', {
                year: 'numeric',
                month: 'short',
                day: 'numeric',
                hour: '2-digit',
                minute: '2-digit'
            });
        },
        
        // Currency formatting
        formatCurrency(amount) {
            if (amount === null || amount === undefined) return '-';
            return new Intl.NumberFormat('en-IN', {
                style: 'currency',
                currency: 'INR',
                minimumFractionDigits: 0,
                maximumFractionDigits: 0
            }).format(amount);
        },
        
        // Severity badge
        getSeverityBadge(severity) {
            const badges = {
                'Critical': 'badge-critical',
                'Moderate': 'badge-moderate',
                'Stable': 'badge-stable'
            };
            return `<span class="badge ${badges[severity] || 'badge-info'}">${severity}</span>`;
        },
        
        // Status badge
        getStatusBadge(status) {
            const badges = {
                'Admitted': 'badge-info',
                'Discharged': 'badge-success',
                'Transferred': 'badge-warning',
                'Observation': 'badge-moderate',
                'Available': 'badge-stable',
                'Occupied': 'badge-critical',
                'Cleaning': 'badge-warning',
                'Maintenance': 'badge-moderate',
                'Active': 'badge-stable',
                'Pending': 'badge-warning',
                'Paid': 'badge-stable',
                'Partial': 'badge-moderate'
            };
            return `<span class="badge ${badges[status] || 'badge-info'}">${status}</span>`;
        },
        
        // Debounce
        debounce(func, wait) {
            let timeout;
            return function(...args) {
                clearTimeout(timeout);
                timeout = setTimeout(() => func.apply(this, args), wait);
            };
        },
        
        // Show notification
        notify(message, type = 'info') {
            const container = document.getElementById('flash-messages') || this.createFlashContainer();
            const flash = document.createElement('div');
            flash.className = `flash flash-${type}`;
            flash.innerHTML = `
                ${message}
                <button class="flash-close" onclick="this.parentElement.remove()">&times;</button>
            `;
            container.appendChild(flash);
            setTimeout(() => flash.remove(), 5000);
        },
        
        createFlashContainer() {
            const container = document.createElement('div');
            container.id = 'flash-messages';
            container.className = 'flash-container';
            document.body.appendChild(container);
            return container;
        }
    };
    
    // Dashboard Auto-refresh
    const Dashboard = {
        init() {
            this.startKpiRefresh();
            this.startNotificationPolling();
        },
        
        startKpiRefresh() {
            if (CareFlow.refreshIntervals.kpi) return;
            
            CareFlow.refreshIntervals.kpi = setInterval(async () => {
                try {
                    const data = await Utils.api('/kpis');
                    this.updateKpis(data);
                } catch (e) {
                    console.error('KPI refresh failed:', e);
                }
            }, 30000); // Every 30 seconds
        },
        
        updateKpis(data) {
            const elements = {
                total_patients: document.getElementById('kpi-total-patients'),
                critical_patients: document.getElementById('kpi-critical-patients'),
                occupied_beds: document.getElementById('kpi-occupied-beds'),
                available_beds: document.getElementById('kpi-available-beds'),
                pending_tasks: document.getElementById('kpi-pending-tasks')
            };
            
            Object.entries(elements).forEach(([key, el]) => {
                if (el && data[key] !== undefined) {
                    el.textContent = data[key];
                }
            });
        },
        
        startNotificationPolling() {
            if (CareFlow.refreshIntervals.notifications) return;
            
            CareFlow.refreshIntervals.notifications = setInterval(async () => {
                try {
                    const data = await Utils.api('/notifications/unread-count');
                    this.updateNotificationBadge(data.count);
                } catch (e) {
                    console.error('Notification poll failed:', e);
                }
            }, 60000); // Every minute
        },
        
        updateNotificationBadge(count) {
            const badge = document.getElementById('notification-badge');
            if (badge) {
                badge.textContent = count;
                badge.style.display = count > 0 ? 'inline-flex' : 'none';
            }
        },
        
        stopAll() {
            Object.values(CareFlow.refreshIntervals).forEach(interval => clearInterval(interval));
            CareFlow.refreshIntervals = {};
        }
    };
    
    // Charts
    const Charts = {
        instances: {},
        
        create(ctx, type, data, options = {}) {
            if (this.instances[ctx]) {
                this.instances[ctx].destroy();
            }
            
            const defaultOptions = {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        position: 'bottom',
                        labels: { usePointStyle: true, padding: 16 }
                    },
                    tooltip: {
                        backgroundColor: '#1e293b',
                        titleFont: { size: 13 },
                        bodyFont: { size: 12 },
                        padding: 12,
                        cornerRadius: 8
                    }
                },
                scales: {
                    x: { grid: { display: false } },
                    y: { 
                        grid: { color: '#e2e8f0' },
                        beginAtZero: true
                    }
                }
            };
            
            this.instances[ctx] = new Chart(ctx, {
                type,
                data,
                options: { ...defaultOptions, ...options }
            });
            
            return this.instances[ctx];
        },
        
        destroy(ctx) {
            if (this.instances[ctx]) {
                this.instances[ctx].destroy();
                delete this.instances[ctx];
            }
        }
    };
    
    // Form Handling
    const Forms = {
        init() {
            document.addEventListener('submit', async (e) => {
                const form = e.target.closest('form[data-ajax]');
                if (!form) return;
                
                e.preventDefault();
                await this.submitAjax(form);
            });
        },
        
        async submitAjax(form) {
            const submitBtn = form.querySelector('button[type="submit"]');
            const originalText = submitBtn?.textContent;
            
            try {
                if (submitBtn) {
                    submitBtn.disabled = true;
                    submitBtn.innerHTML = '<span class="spinner"></span> Saving...';
                }
                
                const formData = new FormData(form);
                const data = Object.fromEntries(formData);
                
                const response = await Utils.api(form.action, {
                    method: form.method || 'POST',
                    body: JSON.stringify(data)
                });
                
                Utils.notify('Saved successfully', 'success');
                
                // Redirect if specified
                if (form.dataset.redirect) {
                    window.location.href = form.dataset.redirect;
                } else if (response.redirect) {
                    window.location.href = response.redirect;
                }
                
            } catch (error) {
                Utils.notify(error.message, 'error');
            } finally {
                if (submitBtn) {
                    submitBtn.disabled = false;
                    submitBtn.textContent = originalText;
                }
            }
        }
    };
    
    // Search/Autocomplete
    const Search = {
        init() {
            document.querySelectorAll('[data-search]').forEach(input => {
                let debounced = Utils.debounce(this.search.bind(this, input), 300);
                input.addEventListener('input', debounced);
                input.addEventListener('focus', () => this.showResults(input));
                
                document.addEventListener('click', (e) => {
                    if (!input.contains(e.target) && !e.target.closest('.search-results')) {
                        this.hideResults(input);
                    }
                });
            });
        },
        
        async search(input) {
            const query = input.value.trim();
            if (query.length < 2) {
                this.hideResults(input);
                return;
            }
            
            try {
                const results = await Utils.api(`/search/patients?q=${encodeURIComponent(query)}`);
                this.showResults(input, results);
            } catch (error) {
                console.error('Search failed:', error);
            }
        },
        
        showResults(input, results = []) {
            let container = input.parentElement.querySelector('.search-results');
            if (!container) {
                container = document.createElement('div');
                container.className = 'search-results';
                container.style.cssText = `
                    position: absolute;
                    top: 100%;
                    left: 0;
                    right: 0;
                    background: var(--color-surface);
                    border: 1px solid var(--color-border);
                    border-radius: var(--radius-md);
                    box-shadow: var(--shadow-lg);
                    max-height: 300px;
                    overflow-y: auto;
                    z-index: 100;
                    margin-top: 4px;
                `;
                input.parentElement.style.position = 'relative';
                input.parentElement.appendChild(container);
            }
            
            if (results.length === 0) {
                container.innerHTML = '<div class="p-3 text-sm text-muted">No results found</div>';
            } else {
                container.innerHTML = results.map(r => `
                    <button type="button" class="search-result-item w-full px-3 py-2 text-left hover:bg-slate-50 border-b border-slate-100 last:border-0"
                        data-patient-id="${r.id}">
                        <div class="font-medium">${r.name}</div>
                        <div class="text-xs text-muted">${r.patient_id} • ${r.severity} • ${r.department || ''}</div>
                    </button>
                `).join('');
                
                container.querySelectorAll('.search-result-item').forEach(btn => {
                    btn.addEventListener('click', () => {
                        const patientId = btn.dataset.patientId;
                        input.value = btn.querySelector('.font-medium').textContent;
                        input.dataset.patientId = patientId;
                        this.hideResults(input);
                        
                        // Trigger custom event
                        input.dispatchEvent(new CustomEvent('patient-select', { detail: { patientId } }));
                    });
                });
            }
            container.style.display = 'block';
        },
        
        hideResults(input) {
            const container = input.parentElement?.querySelector('.search-results');
            if (container) container.style.display = 'none';
        }
    };
    
    // Real-time Updates (Polling)
    const Realtime = {
        init() {
            this.startBedPolling();
            this.startChatPolling();
        },
        
        startBedPolling() {
            if (window.location.pathname.includes('/beds')) {
                CareFlow.refreshIntervals.beds = setInterval(async () => {
                    try {
                        const data = await Utils.api('/beds');
                        this.updateBedDisplay(data);
                    } catch (e) {
                        console.error('Bed poll failed:', e);
                    }
                }, 15000);
            }
        },
        
        updateBedDisplay(beds) {
            // Update bed cards/status indicators
            document.querySelectorAll('[data-bed-id]').forEach(el => {
                const bedId = parseInt(el.dataset.bedId);
                const bed = beds.find(b => b.id === bedId);
                if (bed) {
                    el.dataset.status = bed.status;
                    const badge = el.querySelector('.badge');
                    if (badge) {
                        badge.className = `badge ${Utils.getStatusBadgeClass(bed.status)}`;
                        badge.textContent = bed.status;
                    }
                }
            });
        },
        
        startChatPolling() {
            const chatContainer = document.querySelector('[data-chat-channel]');
            if (chatContainer) {
                CareFlow.refreshIntervals.chat = setInterval(async () => {
                    const channel = chatContainer.dataset.chatChannel;
                    if (!channel) return;
                    
                    const lastMsg = chatContainer.querySelector('[data-msg-id]:last-child');
                    const since = lastMsg?.dataset.msgTimestamp;
                    
                    try {
                        const messages = await Utils.api(`/chat/messages/${channel}${since ? `?since=${since}` : ''}`);
                        messages.forEach(msg => this.appendChatMessage(chatContainer, msg));
                    } catch (e) {
                        console.error('Chat poll failed:', e);
                    }
                }, 5000);
            }
        },
        
        appendChatMessage(container, msg) {
            if (container.querySelector(`[data-msg-id="${msg.id}"]`)) return;
            
            const div = document.createElement('div');
            div.className = 'chat-message p-3 rounded-lg bg-slate-50 border border-slate-200';
            div.dataset.msgId = msg.id;
            div.dataset.msgTimestamp = msg.timestamp;
            div.innerHTML = `
                <div class="flex items-center justify-between mb-1">
                    <span class="font-bold">${msg.sender} <span class="font-normal text-teal-600">(${msg.sender_role})</span></span>
                    <span class="text-xs text-slate-400">${new Date(msg.timestamp).toLocaleTimeString()}</span>
                </div>
                <p>${Utils.escapeHtml(msg.message)}</p>
            `;
            
            const messagesContainer = container.querySelector('.chat-messages') || container;
            messagesContainer.appendChild(div);
            messagesContainer.scrollTop = messagesContainer.scrollHeight;
        }
    };
    
    // Modal Management
    const Modals = {
        open(modalId) {
            const modal = document.getElementById(modalId);
            if (modal) {
                modal.classList.add('open');
                document.body.style.overflow = 'hidden';
                modal.querySelector('[autofocus]')?.focus();
            }
        },
        
        close(modalId) {
            const modal = document.getElementById(modalId) || document.querySelector('.modal.open');
            if (modal) {
                modal.classList.remove('open');
                document.body.style.overflow = '';
            }
        },
        
        init() {
            // Close on overlay click
            document.addEventListener('click', (e) => {
                if (e.target.classList.contains('modal-overlay')) {
                    this.close();
                }
            });
            
            // Close on Escape
            document.addEventListener('keydown', (e) => {
                if (e.key === 'Escape') this.close();
            });
            
            // Close buttons
            document.addEventListener('click', (e) => {
                if (e.target.matches('[data-modal-close]')) {
                    this.close(e.target.closest('.modal').id);
                }
            });
        }
    };
    
    // Table Sorting
    const TableSort = {
        init() {
            document.querySelectorAll('table[data-sortable] th[data-sort]').forEach(th => {
                th.style.cursor = 'pointer';
                th.addEventListener('click', () => this.sort(th));
            });
        },
        
        sort(th) {
            const table = th.closest('table');
            const tbody = table.querySelector('tbody');
            const rows = Array.from(tbody.querySelectorAll('tr'));
            const colIndex = Array.from(th.parentElement.children).indexOf(th);
            const isAsc = th.classList.contains('sort-asc');
            
            // Reset all headers
            table.querySelectorAll('th.sort-asc, th.sort-desc').forEach(h => {
                h.classList.remove('sort-asc', 'sort-desc');
            });
            
            th.classList.add(isAsc ? 'sort-desc' : 'sort-asc');
            
            rows.sort((a, b) => {
                const aVal = a.children[colIndex]?.textContent.trim() || '';
                const bVal = b.children[colIndex]?.textContent.trim() || '';
                
                // Try numeric comparison
                const aNum = parseFloat(aVal.replace(/[^\d.-]/g, ''));
                const bNum = parseFloat(bVal.replace(/[^\d.-]/g, ''));
                
                if (!isNaN(aNum) && !isNaN(bNum)) {
                    return isAsc ? bNum - aNum : aNum - bNum;
                }
                
                return isAsc ? bVal.localeCompare(aVal) : aVal.localeCompare(bVal);
            });
            
            rows.forEach(row => tbody.appendChild(row));
        }
    };
    
    // Initialize on DOM ready
    document.addEventListener('DOMContentLoaded', () => {
        // Initialize all modules
        Forms.init();
        Search.init();
        Realtime.init();
        Modals.init();
        TableSort.init();
        Dashboard.init();
        
        // Global error handler
        window.addEventListener('unhandledrejection', (e) => {
            console.error('Unhandled rejection:', e.reason);
            Utils.notify('An unexpected error occurred', 'error');
        });
        
        // Cleanup on page unload
        window.addEventListener('beforeunload', () => {
            Dashboard.stopAll();
        });
        
        console.log('CareFlow AI initialized');
    });
    
    // Export for global access
    window.CareFlow.Utils = Utils;
    window.CareFlow.Dashboard = Dashboard;
    window.CareFlow.Charts = Charts;
    window.CareFlow.Modals = Modals;
    
})();