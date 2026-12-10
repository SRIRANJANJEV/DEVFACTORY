const { app, BrowserWindow, Tray, Menu, shell, nativeImage } = require('electron');
const path = require('path');
const { spawn, exec } = require('child_process');
const fs = require('fs');

let mainWindow = null;
let tray = null;
let serverProcess = null;
const PORT = 8000;

// Check if server is already running
async function checkServer() {
  try {
    const response = await fetch(`http://127.0.0.1:${PORT}/api/system/health`);
    return response.ok;
  } catch {
    return false;
  }
}

// Start the Python server
function startServer() {
  const isDev = process.env.NODE_ENV === 'development';
  const serverPath = isDev
    ? path.join(__dirname, '..', '.venv', 'Scripts', 'python.exe')
    : path.join(process.resourcesPath, 'python', 'python.exe');

  const scriptPath = isDev
    ? path.join(__dirname, '..', 'backend')
    : path.join(process.resourcesPath, 'backend');

  console.log('Starting server:', serverPath);
  console.log('Script path:', scriptPath);

  serverProcess = spawn(serverPath, ['-m', 'uvicorn', 'devfactory.api.main:app', '--host', '127.0.0.1', '--port', PORT.toString()], {
    cwd: scriptPath,
    env: { ...process.env, DEVFACTORY_ROOT: path.join(app.getPath('userData'), 'data') },
    shell: true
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
}

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1400,
    height: 900,
    minWidth: 1024,
    minHeight: 768,
    icon: path.join(__dirname, 'assets', 'icon.png'),
    title: 'DEVFACTORY',
    frame: true,
    titleBarStyle: 'default',
    backgroundColor: '#0a0a0a',
    webPreferences: {
      nodeIntegration: false,
      contextIsolation: true,
      enableRemoteModule: false,
      preload: path.join(__dirname, 'preload.js'),
      webSecurity: true
    }
  });

  // Load the app
  mainWindow.loadURL(`http://127.0.0.1:${PORT}`);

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
  // Create system tray without icon (the corrupted base64 caused the syntax error)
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
        serverProcess.kill();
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
  const fs = require('fs');
  if (!fs.existsSync(dataDir)) {
    fs.mkdirSync(dataDir, { recursive: true });
  }

  // Check if server is already running
  const serverRunning = await checkServer();
  if (!serverRunning) {
    startServer();
    // Wait for server to start
    await new Promise(resolve => setTimeout(resolve, 3000));
  }

  createWindow();
  createTray();

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      createWindow();
    }
  });

  app.on('window-all-closed', () => {
    // Don't quit on Windows/macOS when all windows closed (keep in tray)
    if (process.platform !== 'darwin') {
      // On Windows, we'll keep running in tray
    }
  });
});

app.on('before-quit', () => {
  if (serverProcess) {
    serverProcess.kill();
  }
});
