Where the installer goes
========================

The site links to:

    /LiveWalla.exe

Upload the built file to the web root on the server — the same folder that
holds index.html — so the path above resolves. It does not need to live in
this project, and keeping it out means you are not re-uploading a large binary
on every deploy.

    public_html/livewalla.norissolutions.com/
    +-- index.html
    +-- assets/
    +-- LiveWalla.exe                <- upload here

To build it:

    cd <folder containing noris_setup.py>
    python -m PyInstaller --onefile --windowed --name LiveWalla noris_setup.py

The result is dist\LiveWalla.exe

After uploading, confirm it downloads rather than opening as text:

    https://livewalla.norissolutions.com/LiveWalla.exe

If the server refuses to serve .exe files, add this to .htaccess in the
web root:

    AddType application/octet-stream .exe
    <Files "*.exe">
        Require all granted
    </Files>
