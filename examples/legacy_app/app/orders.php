<?php
use Symfony\Component\Console\Application;
use Zend_Db_Adapter_Pdo_Mysql;
class OrderController extends LegacyController {}
$connection = mysql_connect('localhost', 'root', '');
$rows = mysql_query('SELECT * FROM orders JOIN customers ON orders.customer_id = customers.id');
