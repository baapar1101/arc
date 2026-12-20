<?php
/**
 * Template Name: کاتالوگ مغازه و صنف
 *
 * @package Hesabix2
 */

if (!defined('ABSPATH')) {
    exit;
}

if (function_exists('hesabix2_catalog_render_viewer')) {
    hesabix2_catalog_render_viewer();
    return;
}

wp_die(esc_html__('کاتالوگ در دسترس نیست.', 'hesabix2'));
