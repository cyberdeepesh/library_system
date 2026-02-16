# core/admin.py
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import User, Category, Author, Book, BookCopy, BorrowRecord, Fine, Reservation, Review

# ==========================================
# 1. USER MANAGEMENT
# ==========================================
@admin.register(User)
class CustomUserAdmin(UserAdmin):
    """
    Customizes the Django User Admin to include our new fields:
    role, phone_number, and max_books_allowed.
    """
    list_display = ('username', 'email', 'first_name', 'last_name', 'role', 'is_staff')
    list_filter = ('role', 'is_staff', 'is_active')
    search_fields = ('username', 'email', 'first_name', 'last_name')
    
    # Add our custom fields to the admin editing screen
    fieldsets = UserAdmin.fieldsets + (
        ('Library Profile', {'fields': ('role', 'phone_number', 'max_books_allowed')}),
    )

# ==========================================
# 2. CATALOG & SEARCH ENTITIES
# ==========================================
@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name',)
    search_fields = ('name',)

@admin.register(Author)
class AuthorAdmin(admin.ModelAdmin):
    list_display = ('last_name', 'first_name')
    search_fields = ('first_name', 'last_name')

@admin.register(Book)
class BookAdmin(admin.ModelAdmin):
    list_display = ('title', 'isbn', 'category', 'publisher', 'publication_year')
    list_filter = ('category', 'publication_year')
    search_fields = ('title', 'isbn', 'publisher')
    # Filter the many-to-many field easily
    filter_horizontal = ('authors',)

# ==========================================
# 3. PHYSICAL INVENTORY
# ==========================================
@admin.register(BookCopy)
class BookCopyAdmin(admin.ModelAdmin):
    list_display = ('book', 'copy_number', 'status', 'location_rack')
    list_filter = ('status', 'location_rack')
    search_fields = ('copy_number', 'book__title', 'book__isbn')

# ==========================================
# 4. CIRCULATION (LOANS & FINES)
# ==========================================
@admin.register(BorrowRecord)
class BorrowRecordAdmin(admin.ModelAdmin):
    list_display = ('student', 'book_copy', 'issue_date', 'due_date', 'is_returned')
    list_filter = ('is_returned', 'issue_date', 'due_date')
    search_fields = ('student__username', 'book_copy__copy_number', 'book_copy__book__title')
    
    # A handy action to quickly mark multiple records as returned
    actions = ['mark_as_returned']

    def mark_as_returned(self, request, queryset):
        queryset.update(is_returned=True)
        self.message_user(request, "Selected records have been marked as returned.")
    mark_as_returned.short_description = "Mark selected records as returned"

@admin.register(Fine)
class FineAdmin(admin.ModelAdmin):
    list_display = ('borrow_record', 'amount', 'is_paid', 'paid_on')
    list_filter = ('is_paid',)
    search_fields = ('borrow_record__student__username',)

# ==========================================
# 5. RESERVATIONS & REVIEWS
# ==========================================
@admin.register(Reservation)
class ReservationAdmin(admin.ModelAdmin):
    list_display = ('student', 'book', 'reservation_date', 'status')
    list_filter = ('status', 'reservation_date')
    search_fields = ('student__username', 'book__title')

@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ('book', 'student', 'rating', 'created_at')
    list_filter = ('rating', 'created_at')
    search_fields = ('book__title', 'student__username')