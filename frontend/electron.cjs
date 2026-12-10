const { app, BrowserWindow, Tray, Menu, shell } = require('electron');
const path = require('path');
const { spawn } = require('child_process');
const fs = require('fs');
const http = require('http');

let mainWindow = null;
let tray = null;
let serverProcess = null;
const PORT = 8000;

// Check if server is already running using Node.js http (more compatible than fetch)
function checkServer() {
  return new Promise((resolve) => {
    const req = http.get(`http://127.0.0.1:${PORT}/api/system/health`, (res) => {
      resolve(res.statusCode === 200);
    });
    req.on('error', () => resolve(false));
    req.setTimeout(2000, () => {
      req.destroy();
      resolve(false);
    });
  });
}

// Start the Python server
function startServer() {
  const isDev = process.env.NODE_ENV === 'development';
  
  // In production, we'll look for Python in the system PATH
  // The backend files should be bundled with the app
  const serverPath = isDev
    ? path.join(__dirname, '..', '.venv', 'Scripts', 'python.exe')
    : 'python'; // Use system Python in production
  
  const scriptPath = isDev
    ? path.join(__dirname, '..', 'backend')
    : path.join(__dirname, '..', 'backend');

  console.log('Starting server with:', serverPath);
  console.log('Script path:', scriptPath);

  serverProcess = spawn(serverPath, ['-m', 'uvicorn', 'devfactory.api.main:app', '--host', '127.0.0.1', '--port', PORT.toString()], {
    cwd: scriptPath,
    env: { ...process.env, DEVFACTORY_ROOT: path.join(app.getPath('userData'), 'data') },
    shell: true,
    detached: false
  });

  serverProcess.stdout.on('data', (data) => {
    console.log(`Server: ${data}`);
  });

  serverProcess.stderr.on('data', (data) => {
    console.error(`Server Error: ${data}`);
  });

  serverProcess.on('close', (code) => {
    console.log(`Server process exited with code ${code}`);
    serverProcess = null;
  });

  serverProcess.on('error', (err) => {
    console.error('Failed to start server:', err);
  });
}

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1400,
    height: 900,
    minWidth: 1024,
    minHeight: 768,
    title: 'DEVFACTORY',
    frame: true,
    titleBarStyle: 'default',
    backgroundColor: '#0a0a0a',
    show: false, // Don't show until loaded
    webPreferences: {
      nodeIntegration: false,
      contextIsolation: true,
      enableRemoteModule: false,
      preload: path.join(__dirname, 'preload.cjs'),
      webSecurity: true
    }
  });

  // Load the app with error handling
  mainWindow.loadURL(`http://127.0.0.1:${PORT}`).catch((err) => {
    console.error('Failed to load URL:', err);
    // Show error page
    mainWindow.loadFile(path.join(__dirname, 'dist', 'index.html'));
  });

  // Show window when ready
  mainWindow.once('ready-to-show', () => {
    mainWindow.show();
  });

  // Open external links in browser
  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    shell.openExternal(url);
    return { action: 'deny' };
  });

  mainWindow.on('closed', () => {
    mainWindow = null;
  });
}

function createTray() {
  // Create tray without icon initially (to avoid icon errors)
  tray = new Tray(nativeImage.createEmpty());
  
  const contextMenu = Menu.buildFromTemplate([
    { label: 'Open DEVFACTORY', click: () => {
      if (mainWindow) {
        mainWindow.show();
        mainWindow.focus();
      } else {
        createWindow();
      }
    }},
    { label: 'Open Data Folder', click: () => {
      shell.openPath(path.join(app.getPath('userData'), 'data'));
    }},
    { type: 'separator' },
    { label: 'Quit', click: () => {
      if (serverProcess) {
        try {
          serverProcess.kill('SIGTERM');
        } catch (e) {
          console.error('Error killing server:', e);
        }
      }
      app.quit();
    }}
  ]);

  tray.setToolTip('DEVFACTORY');
  tray.setContextMenu(contextMenu);

  tray.on('double-click', () => {
    if (mainWindow) {
      mainWindow.show();
      mainWindow.focus();
    } else {
      createWindow();
    }
  });
}

app.whenReady().then(async () => {
  // Create data directory
  const dataDir = path.join(app.getPath('userData'), 'data');
  if (!fs.existsSync(dataDir)) {
    fs.mkdirSync(dataDir, { recursive: true });
  }

  // Check if server is already running
  const serverRunning = await checkServer();
  if (!serverRunning) {
    startServer();
    // Wait for server to start with retries
    let attempts = 0;
    const maxAttempts = 10;
    while (attempts < maxAttempts) {
      await new Promise(resolve => setTimeout(resolve, 1000));
      const isUp = await checkServer();
      if (isUp) break;
      attempts++;
      console.log(`Waiting for server... attempt ${attempts + 1}/${maxAttempts}`);
    }
  }

  createWindow();
  createTray();

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      createWindow();
    }
  });

  app.on('window-all-closed', () => {
    // Don't quit on Windows when all windows closed (keep in tray)
    if (process.platform !== 'darwin') {
      // Keep running in tray
    }
  });
});

app.on('before-quit', () => {
  if (serverProcess) {
    try {
      serverProcess.kill('SIGTERM');
    } catch (e) {
      console.error('Error killing server:', e);
    }
  }
});

// Handle uncaught exceptions
process.on('uncaughtException', (err) => {
  console.error('Uncaught Exception:', err);
  // Don't crash the app
});

process.on('unhandledRejection', (reason, promise) => {
  console.error('Unhandled Rejection at:', promise, 'reason:', reason);
});
