from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from ..auth import login_required
from ..db import query, get_db

stubs_bp = Blueprint('stubs', __name__)


@stubs_bp.route('/food-rescue')
@login_required(roles=['admin', 'auditor', 'charity', 'eatery'])
def food_rescue():
    donations = query("""
        SELECT
            fd.donation_id, fd.food_type, fd.quantity_kg,
            fd.donation_date, fd.status, fd.notes,
            ue.full_name AS eatery_name,
            uc.full_name AS charity_name
        FROM food_donations fd
        JOIN users ue ON ue.user_id = fd.eatery_id
        JOIN users uc ON uc.user_id = fd.charity_id
        ORDER BY fd.donation_date DESC
    """, fetchall=True)

    stats = query("""
        SELECT
            COUNT(*)                                       AS total_donations,
            COALESCE(SUM(quantity_kg), 0)                  AS total_kg,
            COUNT(*) FILTER (WHERE status = 'delivered')   AS delivered
        FROM food_donations
    """, fetchone=True)

    return render_template('stubs/food_rescue.html', donations=donations, stats=stats)


# ---------------------------------------------------------------------------
# MARKETPLACE — fully interactive for citizens, read-only for admin/auditor
# ---------------------------------------------------------------------------

def _marketplace_listings(viewer_id=None):
    return query("""
        SELECT
            ml.listing_id, ml.title, ml.description,
            ml.category, ml.price_pkr, ml.quantity,
            ml.status, ml.city, ml.listed_at,
            ml.seller_id,
            ml.buyer_id,
            u.full_name  AS seller_name,
            b.full_name  AS buyer_name
        FROM marketplace_listings ml
        JOIN users u ON u.user_id = ml.seller_id
        LEFT JOIN users b ON b.user_id = ml.buyer_id
        ORDER BY
            CASE WHEN ml.status = 'active' THEN 0 ELSE 1 END,
            ml.listed_at DESC
    """, fetchall=True)


@stubs_bp.route('/marketplace')
@login_required(roles=['admin', 'auditor', 'citizen'])
def marketplace():
    uid      = session['user_id']
    role     = session['role']
    listings = _marketplace_listings(uid)
    stats    = query("""
        SELECT
            COUNT(*) FILTER (WHERE status = 'active')  AS active,
            COUNT(*) FILTER (WHERE status = 'sold')    AS sold,
            COALESCE(SUM(price_pkr) FILTER (WHERE status = 'active'), 0) AS active_value_pkr
        FROM marketplace_listings
    """, fetchone=True)
    return render_template('stubs/marketplace.html',
                           listings=listings, stats=stats,
                           viewer_id=uid, role=role)


@stubs_bp.route('/marketplace/new', methods=['GET'])
@login_required(roles=['citizen'])
def new_listing_form():
    return render_template('stubs/new_listing.html')


@stubs_bp.route('/marketplace/listings', methods=['POST'])
@login_required(roles=['citizen'])
def create_listing():
    title       = request.form.get('title', '').strip()
    description = request.form.get('description', '').strip() or None
    category    = request.form.get('category', '')
    price_str   = request.form.get('price_pkr', '')
    quantity    = request.form.get('quantity', '1')
    city        = request.form.get('city', '').strip() or None

    if not title or not category or not price_str:
        flash('Title, category, and price are required.', 'danger')
        return redirect(url_for('stubs.new_listing_form'))

    try:
        price_pkr = float(price_str)
        quantity  = int(quantity)
        if price_pkr < 0 or quantity < 1:
            raise ValueError
    except ValueError:
        flash('Price must be non-negative and quantity at least 1.', 'danger')
        return redirect(url_for('stubs.new_listing_form'))

    query("""
        INSERT INTO marketplace_listings
            (seller_id, title, description, category, price_pkr, quantity, city, status)
        VALUES (%s, %s, %s, %s, %s, %s, %s, 'active')
    """, (session['user_id'], title, description, category, price_pkr, quantity, city),
         commit=True)

    flash('Listing posted successfully.', 'success')
    return redirect(url_for('stubs.marketplace'))


@stubs_bp.route('/marketplace/listings/<int:listing_id>/buy', methods=['POST'])
@login_required(roles=['citizen'])
def buy_listing(listing_id):
    uid = session['user_id']

    listing = query(
        'SELECT * FROM marketplace_listings WHERE listing_id = %s',
        (listing_id,), fetchone=True
    )

    if not listing:
        if request.headers.get('HX-Request'):
            return '<p class="text-red-500 text-sm p-4">Listing not found.</p>', 404
        flash('Listing not found.', 'danger')
        return redirect(url_for('stubs.marketplace'))

    if listing['seller_id'] == uid:
        if request.headers.get('HX-Request'):
            return '<p class="text-red-500 text-sm p-4">You cannot buy your own listing.</p>', 400
        flash('You cannot buy your own listing.', 'danger')
        return redirect(url_for('stubs.marketplace'))

    if listing['status'] != 'active':
        if request.headers.get('HX-Request'):
            return '<p class="text-gray-500 text-sm p-4">This item is no longer available.</p>', 409
        flash('This item is no longer available.', 'warning')
        return redirect(url_for('stubs.marketplace'))

    query("""
        UPDATE marketplace_listings
           SET status = 'sold', buyer_id = %s
         WHERE listing_id = %s AND status = 'active'
    """, (uid, listing_id), commit=True)

    if request.headers.get('HX-Request'):
        return render_template('stubs/_listing_bought.html',
                               listing=listing,
                               buyer_name=session['full_name'])

    flash(f'You purchased "{listing["title"]}"!', 'success')
    return redirect(url_for('stubs.marketplace'))


@stubs_bp.route('/marketplace/listings/<int:listing_id>/remove', methods=['POST'])
@login_required(roles=['citizen'])
def remove_listing(listing_id):
    uid = session['user_id']

    listing = query(
        'SELECT * FROM marketplace_listings WHERE listing_id = %s AND seller_id = %s',
        (listing_id, uid), fetchone=True
    )

    if not listing:
        flash('Listing not found or you do not own it.', 'danger')
        return redirect(url_for('stubs.marketplace'))

    if listing['status'] != 'active':
        flash('Only active listings can be removed.', 'warning')
        return redirect(url_for('stubs.marketplace'))

    query("""
        UPDATE marketplace_listings SET status = 'removed' WHERE listing_id = %s
    """, (listing_id,), commit=True)

    if request.headers.get('HX-Request'):
        return render_template('stubs/_listing_removed.html', listing=listing)

    flash('Listing removed.', 'info')
    return redirect(url_for('stubs.marketplace'))
