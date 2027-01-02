/* FashionForge AI — listing drafts tied to saved designs. */
(function () {
  'use strict';
  window.FF = window.FF || {};

  var root;
  var designs = [];
  var listings = [];
  var channels = [
    ['etsy', 'Etsy'],
    ['shopify', 'Shopify'],
    ['instagram', 'Instagram Shop'],
    ['direct', 'Direct storefront']
  ];

  function esc(value) { return FF.esc(value == null ? '' : value); }
  function money(value, currency) {
    try { return new Intl.NumberFormat(undefined, { style: 'currency', currency: currency || 'USD' }).format(Number(value)); }
    catch (_error) { return (currency || 'USD') + ' ' + Number(value || 0).toFixed(2); }
  }

  function load() {
    if (!root) root = document.getElementById('marketplace-root');
    if (!root) return Promise.resolve();
    root.innerHTML = '<div class="ff-market-loading" role="status">Loading saved designs and listing drafts…</div>';
    return Promise.all([
      FF.api.get('/designs', { sort: 'updated', brief: '1' }),
      FF.api.get('/marketplace/listings')
    ]).then(function (results) {
      designs = results[0] || [];
      listings = results[1] || [];
      render();
    }).catch(function (error) {
      root.innerHTML = '<div class="ff-empty">Could not load marketplace workspace: ' + esc(error.message) + '</div>';
    });
  }

  function listingCard(listing) {
    var image = listing.illustrations && listing.illustrations.front || '';
    var statusClass = listing.status === 'published' ? 'ok' : listing.status === 'ready' ? 'accent' : 'warn';
    var channel = channels.filter(function (entry) { return entry[0] === listing.channel; })[0];
    return '<article class="ff-listing-card">' +
      '<div class="ff-listing-art">' + (image || '<span>DESIGN FLAT<br>NOT AVAILABLE</span>') + '</div>' +
      '<div class="ff-listing-details"><div class="ff-listing-overline"><span>' + esc(channel ? channel[1] : listing.channel) + '</span><span class="ff-badge ' + statusClass + '">' + esc(listing.status) + '</span></div>' +
        '<h3>' + esc(listing.title) + '</h3><p>' + esc(listing.description || 'No product description yet.') + '</p>' +
        '<div class="ff-listing-product"><b>' + esc(listing.design_name) + '</b><span>' + esc(listing.fabric_name || listing.garment_type || listing.category) + '</span></div>' +
        '<div class="ff-listing-price">' + esc(money(listing.price, listing.currency)) + '</div>' +
        '<div class="ff-listing-actions">' +
          '<button class="ff-btn ghost sm" data-listing-edit="' + listing.id + '">Edit listing</button>' +
          (listing.listing_url ? '<a class="ff-text-link" href="' + esc(listing.listing_url) + '" target="_blank" rel="noopener noreferrer">Open live listing ↗</a>' : '<span class="ff-small ff-muted">Not connected to a seller account</span>') +
          '<button class="ff-icon-link" data-listing-export="' + listing.id + '" aria-label="Export listing data">↓</button>' +
        '</div>' +
      '</div>' +
    '</article>';
  }

  function editListing(listing) {
    if (!designs.length) {
      FF.toast('Create or save a design before preparing a marketplace listing.', 'info');
      return;
    }
    var current = listing || {};
    var designId = current.design_id || (FF.state.activeDesign() && FF.state.activeDesign().id) || '';
    FF.ui.modal({
      title: listing ? 'Edit listing draft' : 'Prepare a product listing',
      width: '620px',
      html: '<div class="ff-market-form">' +
        '<label class="ff-field"><span class="ff-label">Saved design</span><select id="market-design" class="ff-select">' +
          designs.map(function (design) {
            return '<option value="' + design.id + '"' + (Number(design.id) === Number(designId) ? ' selected' : '') + '>' + esc(design.name) + '</option>';
          }).join('') + '</select></label>' +
        '<div class="ff-split"><label class="ff-field"><span class="ff-label">Sales channel</span><select id="market-channel" class="ff-select">' +
          channels.map(function (item) { return '<option value="' + item[0] + '"' + (current.channel === item[0] ? ' selected' : '') + '>' + esc(item[1]) + '</option>'; }).join('') +
        '</select></label><label class="ff-field"><span class="ff-label">Listing stage</span><select id="market-status" class="ff-select">' +
          '<option value="draft"' + (!current.status || current.status === 'draft' ? ' selected' : '') + '>Draft</option>' +
          '<option value="ready"' + (current.status === 'ready' ? ' selected' : '') + '>Ready to publish</option>' +
          '<option value="published"' + (current.status === 'published' ? ' selected' : '') + '>Published (requires real URL)</option>' +
        '</select></label></div>' +
        '<label class="ff-field"><span class="ff-label">Product title</span><input id="market-title" class="ff-input" maxlength="120" value="' + esc(current.title || '') + '" placeholder="Name the product buyers will see"></label>' +
        '<label class="ff-field"><span class="ff-label">Product description</span><textarea id="market-description" class="ff-textarea" rows="5" maxlength="2500" placeholder="Describe the garment, materials, fit and care. Use only details verified in your design.">' + esc(current.description || '') + '</textarea></label>' +
        '<div class="ff-split"><label class="ff-field"><span class="ff-label">Retail price</span><input id="market-price" class="ff-input" type="number" min="0.01" max="1000000" step="0.01" value="' + esc(current.price || '') + '" placeholder="0.00"></label>' +
        '<label class="ff-field"><span class="ff-label">Currency</span><select id="market-currency" class="ff-select">' +
          ['USD', 'GBP', 'EUR', 'NGN', 'CAD', 'AUD'].map(function (currency) { return '<option value="' + currency + '"' + ((current.currency || 'USD') === currency ? ' selected' : '') + '>' + currency + '</option>'; }).join('') +
        '</select></label></div>' +
        '<label class="ff-field"><span class="ff-label">Published product URL <span class="ff-muted">(only after publishing on the channel)</span></span><input id="market-url" class="ff-input" type="url" value="' + esc(current.listing_url || '') + '" placeholder="https://…"></label>' +
        '<p class="ff-market-disclaimer">This workspace prepares and exports listing information. It does not connect to or publish on Etsy, Shopify or Instagram. Add a real HTTPS listing URL after publishing there.</p>' +
        '<div class="ff-toolbar" style="justify-content:flex-end"><button class="ff-btn ghost" data-close-modal>Cancel</button><button class="ff-btn primary" id="market-save">Save listing</button></div>' +
      '</div>',
      onMount: function (body) {
        body.querySelector('#market-save').onclick = function () {
          var button = body.querySelector('#market-save');
          button.disabled = true;
          FF.api.post('/marketplace/listings', {
            design_id: Number(body.querySelector('#market-design').value),
            channel: body.querySelector('#market-channel').value,
            status: body.querySelector('#market-status').value,
            title: body.querySelector('#market-title').value.trim(),
            description: body.querySelector('#market-description').value.trim(),
            price: body.querySelector('#market-price').value,
            currency: body.querySelector('#market-currency').value,
            listing_url: body.querySelector('#market-url').value.trim()
          }).then(function () {
            FF.ui.closeModal();
            FF.toast('Listing saved to your studio.', 'success');
            return load();
          }).catch(function (error) {
            FF.toast(error.message, 'error');
            button.disabled = false;
          });
        };
      }
    });
  }

  function render() {
    var published = listings.filter(function (item) { return item.status === 'published'; }).length;
    var ready = listings.filter(function (item) { return item.status === 'ready'; }).length;
    var drafts = listings.filter(function (item) { return item.status === 'draft'; }).length;
    var channelsReady = channels.map(function (channel) {
      var count = listings.filter(function (item) { return item.channel === channel[0]; }).length;
      return '<span class="ff-channel-count"><b>' + count + '</b><span>' + esc(channel[1]) + '</span></span>';
    }).join('');

    root.innerHTML =
      '<section class="ff-market-hero"><div class="ff-market-hero-copy"><div class="ff-eyebrow">ATELIER TO CUSTOMER</div>' +
        '<h2>Make it.<br><em>Bring it to market.</em></h2><p>Turn a finished studio design into clear, channel-ready product information. Keep the garment, story and price connected.</p>' +
        '<button class="ff-btn primary" id="market-new">Prepare a listing <span aria-hidden="true">↗</span></button>' +
      '</div><div class="ff-market-stages"><span>01 <b>Design</b></span><i></i><span>02 <b>Develop</b></span><i></i><span>03 <b>Price</b></span><i></i><span>04 <b>Publish</b></span></div></section>' +
      '<section class="ff-market-stats"><div><span>Listing drafts</span><b>' + drafts + '</b></div><div><span>Ready to publish</span><b>' + ready + '</b></div><div><span>Live URLs recorded</span><b>' + published + '</b></div><div class="ff-market-channels">' + channelsReady + '</div></section>' +
      '<section class="ff-market-readiness"><div><div class="ff-eyebrow">SELLER WORKFLOW</div><h2>From sample room to storefront</h2></div>' +
        '<p>Confirm your fit and materials, complete the tech pack, choose a retail price, then publish through your seller account. FashionForge keeps your product copy and real listing link in one place.</p></section>' +
      '<section class="ff-market-listings"><div class="ff-section-heading"><div><div class="ff-eyebrow">YOUR PRODUCT SHEET</div><h2>Listings</h2></div><button class="ff-btn ghost sm" id="market-add">+ New listing</button></div>' +
        (listings.length ? '<div class="ff-listing-grid">' + listings.map(listingCard).join('') + '</div>' :
          '<div class="ff-empty ff-market-empty"><b>No product listings yet</b><span>Start with a saved design. Choose a sales channel, write accurate product details and set a price.</span>' +
          (designs.length ? '<button class="ff-btn primary" id="market-empty-new">Create the first listing</button>' : '<button class="ff-btn primary" id="market-empty-design">Create a design first</button>') + '</div>') +
      '</section>' +
      '<section class="ff-market-channel-note"><span class="ff-market-mark">F</span><div><b>Marketplace connections are not enabled</b><p>These are real saved drafts, not fake channel listings. Sign in to your seller platform to publish; then save its real URL here. Direct API publishing can be added later with separately authorized channel credentials.</p></div></section>';

    root.querySelector('#market-new').onclick = function () { editListing(null); };
    root.querySelector('#market-add').onclick = function () { editListing(null); };
    var emptyNew = root.querySelector('#market-empty-new');
    if (emptyNew) emptyNew.onclick = function () { editListing(null); };
    var emptyDesign = root.querySelector('#market-empty-design');
    if (emptyDesign) emptyDesign.onclick = function () { FF.state.setView('generator'); };
    root.querySelectorAll('[data-listing-edit]').forEach(function (button) {
      button.onclick = function () {
        var selected = listings.filter(function (listing) { return listing.id === Number(button.getAttribute('data-listing-edit')); })[0];
        if (selected) editListing(selected);
      };
    });
    root.querySelectorAll('[data-listing-export]').forEach(function (button) {
      button.onclick = function () {
        var selected = listings.filter(function (listing) { return listing.id === Number(button.getAttribute('data-listing-export')); })[0];
        if (selected) FF.ui.downloadText(selected.title.toLowerCase().replace(/[^a-z0-9]+/g, '-') + '-listing.json',
          JSON.stringify(selected, null, 2), 'application/json');
      };
    });
  }

  FF.MarketplaceView = { init: function () { root = document.getElementById('marketplace-root'); }, reload: load };
})();
