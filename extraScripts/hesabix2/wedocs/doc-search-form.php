<form
    role="search"
    method="get"
    class="search-form wedocs-search-form"
    action="<?php echo esc_url( home_url( '/' ) ); ?>"
>
    <div class="wedocs-search-input relative">
        <input
            name="s"
            type="search"
            class="search-field w-full pl-12 pr-4 py-3.5 border border-slate-200 rounded-2xl bg-white text-slate-700 placeholder-slate-400 focus:ring-2 focus:ring-brand-500 focus:border-brand-500 transition-all"
            value="<?php echo esc_attr( get_search_query() ); ?>"
            title="<?php echo esc_attr_x( 'Search for:', 'label', 'wedocs' ); ?>"
            placeholder="<?php echo esc_attr_x( 'جستجو در راهنما یا سوال خود را بنویسید...', 'placeholder', 'wedocs' ); ?>"
        />
        <input type="hidden" name="post_type" value="docs" />
        <button
            type="submit"
            class="search-submit absolute right-3 top-1/2 -translate-y-1/2 w-10 h-10 rounded-xl bg-brand-500 text-white flex items-center justify-center hover:bg-brand-600 transition-colors"
            aria-label="<?php echo esc_attr_x( 'جستجو', 'label', 'wedocs' ); ?>"
        >
            <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z"/></svg>
        </button>
    </div>
</form>
