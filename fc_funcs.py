import sys
import numpy as np
import pandas as pd
from funcs_obs import coords_conv
import matplotlib.pyplot as plt
from matplotlib import rcParams
import requests

from io import BytesIO, StringIO
from astropy.io import fits
from astropy.wcs import WCS
from astropy.wcs.utils import proj_plane_pixel_scales
import astropy.units as u
from astropy.table import Table
from astropy.coordinates import SkyCoord
from astropy.visualization import ZScaleInterval
from astropy.visualization.wcsaxes import WCSAxes, add_scalebar, SphericalCircle
import warnings
warnings.filterwarnings('ignore')

rcParams['font.family'] = 'serif'
rcParams['font.serif'] = ['Dejavu Serif']
# rcParams['savefig.dpi'] = 100
# rcParams['figure.dpi'] = 100


surveys = {
    'legacy': {
         'label': 'Legacy Survey',
         'pix_scale': 0.262,
         'size_scaling': 60/0.262},
    'ps1': {
         'label': 'Pan-STARRS',
         'pix_scale': 0.25,
         'size_scaling': 60/0.25},
    'skymapper': {
         'label': 'SkyMapper',
         'pix_scale': 0.50,
         'size_scaling': 1/60},
    '2mass': {
         'label': '2MASS',
         'pix_scale': 2.00,
         'size_scaling': 1/60},
    'ukidss': {
         'label': 'UKIDSS',
         'pix_scale': 0.4,
         'size_scaling': 1/60}
}

def get_images(ra,dec,filters="grizy"):  
    """Query ps1filenames.py service to get a list of images

    Parameters:
    -----------
    ra, dec: Source position [deg]
    size: Image size in pixels (0.25 arcsec/pixel)
    filters: string with filters to include
    
    Returns:
    --------
    Table: Table with the results
    """

    service = "https://ps1images.stsci.edu/cgi-bin/ps1filenames.py"
    url = f"{service}?ra={ra}&dec={dec}&filters={filters}"
    table = Table.read(url, format='ascii')
    return table


def get_url(ra, dec, size, filt, output_size=None, format="jpg"):
    """
    Get URL for images in the table.

    Parameters:
    -----------
    ra, dec: Source position [deg]
    size: Size in pixels (0.25 arcsec/pixel)
    output_size = Output (display) image size in pixels (default = size). No effect for fits format images.
    format = data format ("jpg", "png" or "fits")

    Returns:
    --------
    url: String with url of the image
    """
    
    if format not in ("jpg","png","fits"):
        raise ValueError("Invalid format. Please choose among jpg, png, fits.")
    table = get_images(ra,dec,filters=filt)
    url = (f"https://ps1images.stsci.edu/cgi-bin/fitscut.cgi?"
           f"ra={ra}&dec={dec}&size={size}&format={format}")
    if output_size:
        url = url + "&output_size={}".format(output_size)
    else:
        url = url + "&output_size={}".format(size)
    # sort filters from red to blue
    urlbase = url + "&red="
    url = []
    for filename in table['filename']:
        url.append(urlbase+filename)
        
    if url == []:
        print(f"Failed to retrieve from PS1.")
        return 
    return url


def get_marker_size(marker_size_arcsec, dpi, wcs):

    pixel_scale = proj_plane_pixel_scales(wcs)[0] * 3600
    marker_size_pix = marker_size_arcsec / pixel_scale
    marker_size_points = (marker_size_pix / dpi) * 72

    return marker_size_points, pixel_scale

def has_valid_data(data):
    if data is None:
        return False
    finite = np.isfinite(data)
    return finite.any() and np.nanstd(data[finite]) > 0

def execute_query(survey, ra, dec, size, filt):

    survey_data = surveys[f"{survey}"]
    size_scaled = size * survey_data['size_scaling']
    if survey.lower() == 'legacy':
        for layer in ('ls-dr10', 'ls-dr9'):
            url = (f'https://www.legacysurvey.org/viewer/cutout.fits?ra={ra:.4f}&dec={dec:.4f}&size={size_scaled:.0f}&layer={layer}&pixscale={surveys["legacy"]["pix_scale"]:.3f}&bands={filt}')
            response = requests.get(url)
            if response.status_code != 200:
                continue
            hdul = fits.open(BytesIO(response.content))
            if has_valid_data(hdul[0].data):
                print(f"Using layer {layer}")
                return hdul
        print('No valid Legacy Survey data at this position/band. Try another survey (e.g. ps1).')
        return None
    elif survey.lower() == 'ps1':
        url = get_url(ra, dec, size=f"{size_scaled:.0f}", filt=f"{filt}", format="fits")
        if url is None:
            print('Invalid request, try with a different catalogue.')
            return None
        else:
            url = url[0]
    elif survey.lower() == 'skymapper':
        url = f'https://api.skymapper.nci.org.au/public/siap/dr4/query?POS={ra:.4f},{dec:.4f}&SIZE={size_scaled:.3f}&BAND={filt}&FORMAT=image/fits&INTERSECT=covers&RESPONSEFORMAT=CSV'
    elif survey.lower() == '2mass' or survey.lower() == 'ukidss':
        survey_request = survey+'-'+f"{filt.upper()}"
        url = ("https://skyview.gsfc.nasa.gov/current/cgi/runquery.pl?"
                f"Position={ra},{dec}"
                f"&Survey={survey_request.upper()}"
                f"&Size={size_scaled}"
                "&Return=FITS")
    
    else:
        print('Invalid survey required!')
        return None
        
    print(f"Retrieving from {url}")

    response = requests.get(url)
    if response.status_code == 200:
        if survey.lower() == 'legacy' or survey.lower() == 'ps1' or survey.lower() == '2mass' or survey.lower() == 'ukidss':
            fits_data = fits.open(BytesIO(response.content))
        elif survey.lower() == 'skymapper':
            df = pd.read_csv(StringIO(response.text))
            fits_url = df.iloc[0]['get_fits']
            fits_response = requests.get(fits_url)
    
            if fits_response.status_code == 200:
                fits_data = fits.open(BytesIO(fits_response.content))
        return fits_data
    else:
        print('Invalid request, try with a different catalogue.')
        return None

## Excecute query with automatic search if one fails
def execute_query_iterate(ra, dec, size, filt, n_iter=0):

    survey_order = ['legacy', 'ps1', 'skymapper']
    if n_iter >= len(survey_order):
        raise RuntimeError("All surveys attempted, but none returned a valid result.")
    
    survey = survey_order[n_iter]

    survey_data = surveys[f"{survey}"]
    size_scaled = size * survey_data['size_scaling']

    if survey.lower() == 'legacy':
        url = f'https://www.legacysurvey.org/viewer/cutout.fits?ra={ra:.4f}&dec={dec:.4f}&size={size_scaled:.0f}&layer=ls-dr10&pixscale={surveys["legacy"]["pix_scale"]:.3f}&bands={filt}'
    elif survey.lower() == 'ps1':
        url = get_url(ra, dec, size=f"{size_scaled:.0f}", filt=f"{filt}", format="fits")
        if url is None:
            print("Trying next catalogue...")
            return execute_query_iterate(ra, dec, size, filt, n_iter=n_iter + 1)
        url = url[0]

    elif survey.lower() == 'skymapper':
        url = f'https://api.skymapper.nci.org.au/public/siap/dr4/query?POS={ra:.4f},{dec:.4f}5&SIZE={size_scaled:.3f}&BAND={filt}&FORMAT=image/fits&INTERSECT=covers&RESPONSEFORMAT=CSV'
    else:
        raise ValueError('Invalid survey required!')
        
    print(f"Retrieving from {url}")

    response = requests.get(url)
    if response.status_code == 200:
        if survey.lower() == 'legacy' or survey.lower() == 'ps1':
            fits_data = fits.open(BytesIO(response.content))
        elif survey.lower() == 'skymapper':
            df = pd.read_csv(StringIO(response.text))
            if df.empty:
                return None, "skymapper"
            fits_url = df.iloc[0]['get_fits']
            fits_response = requests.get(fits_url)
    
            if fits_response.status_code == 200:
                fits_data = fits.open(BytesIO(fits_response.content))
        return fits_data, survey
    else:
        print(f"Failed to retrieve from {survey.upper()}.")
        print("Trying next catalogue...")
        return execute_query_iterate(ra, dec, size, filt, n_iter=n_iter + 1)

def _retrieve_data(mode, filt, ra, dec, size, survey=None):
    
    if mode == 'single':
        if filt.lower() in ("u", "g", "r", "i", "z"):
            if not survey in ("legacy", "ps1", "skymapper"):
                return "Mismatch between filter and survey requested."
        if filt.lower() in ("j", "h", "k", "y"):
            if not survey in ("2mass", "ukidss"):
                return "Mismatch between filter and survey requested."
        fits_data = execute_query(survey,ra,dec,size,filt) # arcmin*60*pixelscale for Legacy/PS1, input is in pixel corresponding to arcsec
    elif mode == 'search':
        fits_data, survey = execute_query_iterate(ra,dec,size,filt)
    else:
        raise ValueError("Invalid mode specified. Allowed values are 'single' and 'search'.")
    survey_data = surveys[survey]

    return fits_data, survey_data

def create_fc(ra_hms, dec_dms, size, filt, errorbox, transient_name=None, mode='search', prop_ra=None, prop_dec=None):

    _, ra,dec = coords_conv(ra_hms,dec_dms)
    fits_data, survey_data = _retrieve_data(mode, filt, ra, dec, size)

    if not fits_data:
        if survey_data['label'].lower()=='skymapper':
            return 'No data found in Legacy, PS1, SkyMapper surveys.'
        
        else:
            return 'Invalid fits data returned.'

    data = fits_data[0].data
    if not has_valid_data(fits_data[0].data):
        return 'Empty image returned for this position/filter.'
    wcs = WCS(fits_data[0].header)

    fig, ax = plt.subplots(1, 1, subplot_kw={'projection': wcs}, figsize=(7,7), constrained_layout=True, dpi=150)

    # Display image and afterglow coordinates
    x1, x2 = ZScaleInterval().get_limits(data)
    ax.imshow(data, vmin=x1, vmax=x2, origin='lower', cmap='gray_r')
    
    c = SphericalCircle((ra * u.deg, dec * u.deg), errorbox * u.arcsec, transform=ax.get_transform('fk5'), edgecolor='red', facecolor='none', lw=2)
    ax.add_patch(c)
    #ax.scatter(ra, dec, transform=ax.get_transform('fk5'), s=errorbox, edgecolor='red', facecolor='none', lw=2) ##/survey_data['pix_scale']
    
    if transient_name is not None:
        ax.text(float(ra)+0.002, float(dec)+0.002, f'{transient_name}', transform=ax.get_transform('fk5'), fontsize='large')
    
    # Add scale
    add_scalebar(ax, length=((size/4)/60), corner='bottom right', label=f'{size*60/4:.1f}"', color="black", fontproperties=dict(weight='bold', size='medium'))

    # Add compass
    wcsc = wcs.celestial
    ny, nx = data.shape
    x0, y0 = 0.85 * nx, 0.80 * ny
    origin = wcsc.pixel_to_world(x0, y0)
    pixscale = proj_plane_pixel_scales(wcsc)[0] * u.deg
    length = 0.1 * min(nx, ny) * pixscale

    for label, pa in (('N', 0*u.deg), ('E', 90*u.deg)):
        x1c, y1c = wcsc.world_to_pixel(origin.directional_offset_by(pa, length))
        ax.annotate('', xy=(x1c, y1c), xytext=(x0, y0), arrowprops=dict(facecolor='black', edgecolor='black', width=0.5, headwidth=6, headlength=8))
        ax.text(x0 + 1.2*(x1c - x0), y0 + 1.2*(y1c - y0), label, ha='center', va='center', fontsize=10)
    
    # Add proper motion arrow, if any
    if prop_ra is not None or prop_dec is not None:
        pm_scale = 100
        start = SkyCoord(ra*u.deg, dec*u.deg)
        end = start.spherical_offsets_by((prop_ra or 0)*pm_scale*u.arcsec, (prop_dec or 0)*pm_scale*u.arcsec)
        x0, y0 = wcs.world_to_pixel(start)
        x1, y1 = wcs.world_to_pixel(end)
        ax.annotate('', xy=(x1, y1), xytext=(x0, y0), arrowprops=dict(arrowstyle='->', color='red', lw=2))

        # delta_ra = (prop_ra  * pm_scale) / 3600 / np.cos(np.radians(float(dec)))
        # delta_dec = (prop_dec * pm_scale) / 3600
        # ra_end = float(ra)  + delta_ra
        # dec_end = float(dec) + delta_dec
        # ax.annotate('', xy=(ra_end, dec_end), xytext=(float(ra), float(dec)), xycoords=ax.get_transform('fk5'), textcoords=ax.get_transform('fk5'),
        #     arrowprops=dict(color='red', arrowstyle='->', lw=2))

    # Transient info
    first_part = f"{transient_name} - " if transient_name is not None else ''
    ax.text(0.03, 0.097, f"{first_part}{survey_data['label']} {size:.1f}' x {size:.1f}'\nRA={ra_hms} ({ra:.3f})\nDec={dec_dms} ({dec:.3f})",
            transform=ax.transAxes, fontsize='medium', va='center', ha='left', color='black', zorder=4,
            bbox=dict(facecolor='white', edgecolor='black', boxstyle='round,pad=0.2', alpha=0.8))
    if filt.lower() in ['j','h','k']:
        filt = filt.upper()
    second_part = f" for {transient_name}" if transient_name is not None else ''
    ax.set_xlabel('RA',fontsize='large'); ax.set_ylabel('Dec',fontsize='large'); ax.set_title(f"${filt}$-band finding chart{second_part}",fontsize='x-large',pad=20)
    ax.coords.grid(True, color='black', linewidth=0.5)
    fig.show()
    return 'Success'