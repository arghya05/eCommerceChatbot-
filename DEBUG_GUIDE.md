# 🔍 Debugging Guide for E-commerce Chatbot

This guide shows you how to enable comprehensive debugging and call tracing for the application.

## 🚀 Quick Start - Enable Debug Mode

### 1. **Start in Debug Mode**
```bash
# Start both backend and frontend with debug logging
./start-debug.sh
```

### 2. **Manual Debug Setup**
```bash
# Set environment variables
export DEBUG=true
export ENVIRONMENT=development

# Start backend with debug logging
cd backend
uvicorn main:app --reload --log-level debug

# Start frontend (in another terminal)
cd frontend  
npm run dev
```

## 📊 **Debug Endpoints**

Once debug mode is enabled, you can access these endpoints:

- **Health Check**: `http://localhost:8000/debug/health`
- **Recent Logs**: `http://localhost:8000/debug/logs/recent`
- **Cache Stats**: `http://localhost:8000/debug/cache/stats`
- **RAG Stats**: `http://localhost:8000/debug/rag/stats`

## 🔍 **Backend Debugging**

### **Log Files**
- `logs/debug.log` - Detailed application logs
- `logs/backend-debug.log` - Backend server logs
- `logs/backend.log` - Standard backend logs

### **Watch Logs in Real-time**
```bash
# Watch all debug logs
tail -f logs/debug.log

# Watch backend logs
tail -f logs/backend-debug.log

# Filter specific components
tail -f logs/debug.log | grep "langgraph_flow"
tail -f logs/debug.log | grep "rag_service"
tail -f logs/debug.log | grep "websocket"
```

### **Debug Specific Components**
```python
# In your Python code, add detailed logging
import logging
logger = logging.getLogger(__name__)

# Different log levels
logger.debug("Detailed debug information")
logger.info("General information")
logger.warning("Warning message")
logger.error("Error occurred")

# Log with context
logger.debug(f"Processing query: {query}", extra={
    'user_id': user_id,
    'tenant_id': tenant_id,
    'step': 'query_processing'
})
```

### **Trace Function Calls**
```python
# Add to any Python file for function tracing
import logging
logger = logging.getLogger(__name__)

def my_function(param1, param2):
    logger.debug(f"ENTER my_function(param1={param1}, param2={param2})")
    try:
        result = do_something()
        logger.debug(f"EXIT my_function -> {result}")
        return result
    except Exception as e:
        logger.error(f"ERROR my_function -> {e}")
        raise
```

## 🌐 **Frontend Debugging**

### **Browser Console**
Open browser DevTools (F12) and check:
- **Console**: JavaScript logs and errors
- **Network**: API calls and WebSocket messages
- **Application**: Local storage and session data

### **WebSocket Debugging**
```javascript
// In browser console, access debug helpers
debugLog.websocket('test', { message: 'Testing WebSocket debug' })
debugLog.component('ProductCarousel', 'render', { products: [] })
debugLog.api('POST', '/api/chat', { query: 'test' }, { response: 'ok' })
```

### **React DevTools**
1. Install React DevTools browser extension
2. Open DevTools → React tab
3. Enable "Profiler" for performance debugging
4. Use "Components" tab to inspect component state

## 🔧 **Debugging Specific Issues**

### **WebSocket Connection Issues**
```bash
# Check WebSocket connection
curl -i -N -H "Connection: Upgrade" -H "Upgrade: websocket" \
  -H "Sec-WebSocket-Key: test" -H "Sec-WebSocket-Version: 13" \
  http://localhost:8000/ws/chat
```

### **RAG/Search Issues**
```bash
# Check RAG service health
curl http://localhost:8000/debug/rag/stats

# Check cache statistics
curl http://localhost:8000/debug/cache/stats
```

### **Database Issues**
```bash
# Check database connection (if using SQLite)
sqlite3 data/chatbot.db ".tables"
sqlite3 data/chatbot.db "SELECT * FROM sessions LIMIT 5;"
```

## 📈 **Performance Debugging**

### **Backend Performance**
```python
# Add timing to your functions
import time
start_time = time.time()
result = expensive_operation()
duration = time.time() - start_time
logger.info(f"Operation took {duration:.2f} seconds")
```

### **Frontend Performance**
```javascript
// Use performance API
performance.mark('search-start')
await performSearch()
performance.mark('search-end')
performance.measure('search-duration', 'search-start', 'search-end')
console.log(performance.getEntriesByName('search-duration'))
```

## 🐛 **Common Debugging Scenarios**

### **1. Search Not Working**
```bash
# Check logs for RAG service
tail -f logs/debug.log | grep "rag_service"

# Check FAISS index
curl http://localhost:8000/debug/rag/stats

# Test search directly
curl -X POST http://localhost:8000/api/search \
  -H "Content-Type: application/json" \
  -d '{"query": "shoes", "tenant_id": "demo_tenant"}'
```

### **2. WebSocket Issues**
```bash
# Check WebSocket logs
tail -f logs/debug.log | grep "websocket"

# Check connection status
curl http://localhost:8000/debug/health
```

### **3. Cache Issues**
```bash
# Check cache stats
curl http://localhost:8000/debug/cache/stats

# Clear cache if needed
./clear_embeddings.sh cache
```

## 🔧 **Advanced Debugging**

### **Python Debugger (pdb)**
```python
# Add breakpoint in your code
import pdb; pdb.set_trace()

# Or use ipdb for better interface
import ipdb; ipdb.set_trace()
```

### **VS Code Debugging**
1. Create `.vscode/launch.json`:
```json
{
  "version": "0.2.0",
  "configurations": [
    {
      "name": "Debug Backend",
      "type": "python",
      "request": "launch",
      "program": "${workspaceFolder}/backend/main.py",
      "console": "integratedTerminal",
      "env": {
        "DEBUG": "true"
      }
    }
  ]
}
```

### **Network Debugging**
```bash
# Monitor network traffic
sudo tcpdump -i lo0 port 8000

# Check port usage
lsof -i :8000
lsof -i :3000
```

## 📝 **Debug Checklist**

When debugging issues:

- [ ] Check `logs/debug.log` for recent errors
- [ ] Verify services are running (`./status-chatbot.sh`)
- [ ] Check debug endpoints for service health
- [ ] Look at browser console for frontend errors
- [ ] Check WebSocket connection in Network tab
- [ ] Verify environment variables are set
- [ ] Check cache and database status
- [ ] Test individual components in isolation

## 🆘 **Getting Help**

If you're still stuck:

1. **Collect Debug Info**:
   ```bash
   # Save recent logs
   tail -100 logs/debug.log > debug-output.txt
   
   # Get service status
   curl http://localhost:8000/debug/health >> debug-output.txt
   ```

2. **Include Context**:
   - What were you trying to do?
   - What error messages did you see?
   - What's in the debug logs?
   - Browser console errors?

3. **Test in Isolation**:
   - Try the backend API directly with curl
   - Test individual components
   - Check if it works with different data

Happy debugging! 🐛→✨